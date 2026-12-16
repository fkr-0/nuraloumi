/* SPDX-License-Identifier: MIT */
/* Optional native Soie backend. All shell and presentation operations are
 * owned by this thread; the RPC transport is private and bounded. */
#define _GNU_SOURCE
#include "shell.h"
#include "surface.h"
#include <json-glib/json-glib.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <unistd.h>

#define MAX_TABS 6
#define MAX_FRAME 8192
#define SOCKET_LEAF "nura-soie.sock"
#define CLIENT_MS 300
struct tab {
    shell *page;
    char *title;
};
struct engine {
    struct tab *tabs[MAX_TABS];
    unsigned count, active;
    struct ns_surface *surface;
    int initial_ready;
    int javascript;
    char *surface_title;
};
static volatile sig_atomic_t stopping;
static void quit_signal(int sig) { (void)sig; stopping = 1; }

static char *display_text(const char *text, size_t max)
{
    char *valid = g_utf8_make_valid(text ? text : "", -1);
    GString *out = g_string_sized_new(64);
    for (const char *p = valid; *p; p = g_utf8_next_char(p)) {
        const char *next = g_utf8_next_char(p);
        if (out->len + (size_t)(next - p) > max) break;
        if (!g_unichar_iscntrl(g_utf8_get_char(p))) g_string_append_len(out, p, next - p);
    }
    g_free(valid);
    return g_string_free(out, FALSE);
}
static void title_changed(void *data, const char *title)
{
    struct tab *t = data;
    g_free(t->title);
    t->title = display_text(title, 256);
}
static void address_changed(void *data, const char *url)
{
    struct tab *t = data;
    /* Upstream only emits title changes, including across reloads. Preserve
     * the last title until the actual title callback replaces it. */
    if (!t->title) t->title = display_text(url, 256);
}
static void deny_download(void *data, unsigned id, const char *url,
                          const char *type, long long total, char *dest, size_t size)
{
    (void)data; (void)id; (void)url; (void)type; (void)total;
    if (size) dest[0] = 0;
}
static struct tab *tab_new(int scripts)
{
    struct tab *t = g_new0(struct tab, 1);
    const struct shell_ui ui = {
        .title = title_changed, .address = address_changed, .download = deny_download
    };
    t->page = shell_new(&ui, t, scripts);
    shell_private(t->page);
    shell_load(t->page, "about:blank");
    return t;
}
static void tab_free(struct tab *t)
{
    shell_free(t->page);
    g_free(t->title);
    g_free(t);
}
static void activate(struct engine *e, unsigned n)
{
    if (e->count && e->active < e->count && e->active != n)
        shell_visible(e->tabs[e->active]->page, 0);
    e->active = n;
    shell_visible(e->tabs[n]->page, 1);
    if (e->surface) {
        ns_surface_set_shell(e->surface, e->tabs[n]->page, 1);
        g_clear_pointer(&e->surface_title,g_free);
    }
}
static void close_tab(struct engine *e, unsigned n)
{
    unsigned previous = e->active;
    if (n == previous && e->surface) ns_surface_set_shell(e->surface, NULL, 1);
    tab_free(e->tabs[n]);
    for (unsigned i = n + 1; i < e->count; ++i) e->tabs[i - 1] = e->tabs[i];
    --e->count;
    if (!e->count) { e->tabs[0] = tab_new(e->javascript); e->count = 1; }
    /* The old active index may now name another page: avoid deactivating it
     * through activate() by explicitly reconciling all visibility. */
    e->active = previous > n ? previous - 1 : previous;
    if (e->active >= e->count) e->active = e->count - 1;
    for (unsigned i = 0; i < e->count; ++i) shell_visible(e->tabs[i]->page, i == e->active);
    activate(e, e->active);
}
static int loading(struct tab *t)
{
    const char *text = NULL;
    return shell_loading(t->page, &text) > 0;
}
static void key(JsonBuilder *b, const char *k) { json_builder_set_member_name(b, k); }
static void str(JsonBuilder *b, const char *k, const char *v)
{ key(b,k); json_builder_add_string_value(b,v ? v : ""); }
static void num(JsonBuilder *b, const char *k, int v)
{ key(b,k); json_builder_add_int_value(b,v); }
static void flag(JsonBuilder *b, const char *k, int v)
{ key(b,k); json_builder_add_boolean_value(b,v != 0); }
static void tab_json(JsonBuilder *b, struct tab *t, int full)
{
    char *uri = display_text(shell_url(t->page), full ? 4096 : 512);
    str(b,"uri",uri);
    g_free(uri);
    str(b,"title",t->title);
    flag(b,full ? "is_loading" : "loading",loading(t));
    if (full) {
        flag(b,"can_go_back",shell_can_go(t->page,-1));
        flag(b,"can_go_forward",shell_can_go(t->page,1));
        flag(b,"bookmarked",0);
    }
}
static int valid_url(const char *s)
{
    if (!s || strlen(s) > 4096 || !*s) return 0;
    for (const char *p=s; *p; p=g_utf8_next_char(p))
        if (g_unichar_iscntrl(g_utf8_get_char(p))) return 0;
    if (strcmp(s,"about:blank")==0) return 1;
    GUri *u = g_uri_parse(s,G_URI_FLAGS_NONE,NULL);
    if (!u) return 0;
    const char *scheme=g_uri_get_scheme(u), *host=g_uri_get_host(u);
    int ok=scheme && (strcmp(scheme,"http")==0 || strcmp(scheme,"https")==0)
        && host && *host && !g_uri_get_userinfo(u);
    g_uri_unref(u);
    return ok;
}
static const char *dispatch(struct engine *e, const char *cmd, const char *arg, JsonBuilder *b)
{
    struct tab *t=e->tabs[e->active];
    if (!strcmp(cmd,"open")) {
        if (!valid_url(arg)) return "invalid_argument";
        shell_load(t->page,arg);
    } else if (!strcmp(cmd,"tab-select") || !strcmp(cmd,"tab-close")) {
        if (!arg || strlen(arg)!=1 || *arg<'0' || *arg>'5') return "invalid_argument";
        unsigned n=(unsigned)(*arg-'0');
        if (n>=e->count) return "invalid_tab";
        if (!strcmp(cmd,"tab-select")) activate(e,n); else close_tab(e,n);
    } else if (!strcmp(cmd,"bookmarks")) {
        if (arg && (strlen(arg)!=1 || *arg<'0' || *arg>'7')) return "invalid_argument";
        /* The shared chrome expects a paginated snapshot even when the
         * backend advertises no bookmarks. Do not invent stored entries. */
        key(b,"entries");json_builder_begin_array(b);json_builder_end_array(b);
        num(b,"total",0);num(b,"offset",arg ? (*arg-'0')*8 : 0);
    } else {
        if (arg) return "invalid_argument";
        if (!strcmp(cmd,"uri")) {
            tab_json(b,t,1);
            str(b,"initial_load",e->initial_ready ? "finished" : "pending");
        } else if (!strcmp(cmd,"tabs")) {
            num(b,"active",(int)e->active);
            key(b,"tabs");json_builder_begin_array(b);
            for (unsigned i=0;i<e->count;++i) {
                json_builder_begin_object(b);tab_json(b,e->tabs[i],0);json_builder_end_object(b);
            }
            json_builder_end_array(b);
        } else if (!strcmp(cmd,"capabilities")) {
            str(b,"backend","soie");num(b,"protocol",1);
            str(b,"engine_version",soie_version());
            flag(b,"navigation",1);flag(b,"history",1);flag(b,"tabs",1);
            flag(b,"javascript",e->javascript);flag(b,"downloads",0);flag(b,"stop",0);
            flag(b,"bookmarks",0);flag(b,"recent",0);flag(b,"structured_load_errors",0);
            flag(b,"wayland",e->surface!=NULL);
            flag(b,"process_sandbox",0);
        } else if (!strcmp(cmd,"tab-new")) {
            if (e->count==MAX_TABS) return "tab_limit";
            unsigned n=e->count++;
            e->tabs[n]=tab_new(e->javascript);activate(e,n);
        } else if (!strcmp(cmd,"back") || !strcmp(cmd,"forward")) {
            int delta=!strcmp(cmd,"back") ? -1 : 1;
            if (!shell_can_go(t->page,delta)) return "history_unavailable";
            shell_history(t->page,delta);
        } else if (!strcmp(cmd,"reload")) {
            shell_reload(t->page);
        } else if (!strcmp(cmd,"stop") || !strcmp(cmd,"recent") || !strcmp(cmd,"bookmark-toggle")) {
            return "unsupported";
        } else return "unknown_command";
    }
    if (e->surface) ns_surface_invalidate(e->surface);
    return NULL;
}
static char *error_reply(const char *code)
{ return g_strdup_printf("{\"ok\":false,\"error\":\"%s\"}\n",code); }
static int string_node(JsonNode *n)
{ return n && JSON_NODE_HOLDS_VALUE(n) && json_node_get_value_type(n)==G_TYPE_STRING; }
static char *handle(struct engine *e, const char *data, size_t len)
{
    char *out=NULL;
    JsonParser *p=json_parser_new();
    if (!len || !g_utf8_validate(data,(gssize)len,NULL) || memchr(data,0,len)
        || g_strstr_len(data,(gssize)len,"\\u0000")
        || !json_parser_load_from_data(p,data,(gssize)len,NULL)) {
        out=error_reply("invalid_json");goto done;
    }
    JsonNode *root=json_parser_get_root(p);
    if (!root || !JSON_NODE_HOLDS_OBJECT(root)) {out=error_reply("invalid_request");goto done;}
    JsonObject *obj=json_node_get_object(root);
    JsonNode *c=json_object_get_member(obj,"command"), *a=json_object_get_member(obj,"argument");
    if (!string_node(c) || json_object_get_size(obj)>2 ||
        (json_object_get_size(obj)==2 && !a) || (a && !string_node(a))) {
        out=error_reply("invalid_request");goto done;
    }
    JsonBuilder *b=json_builder_new();
    json_builder_begin_object(b);flag(b,"ok",1);key(b,"result");json_builder_begin_object(b);
    const char *error=dispatch(e,json_node_get_string(c),a ? json_node_get_string(a) : NULL,b);
    json_builder_end_object(b);json_builder_end_object(b);
    if (error) out=error_reply(error);
    else {
        JsonNode *n=json_builder_get_root(b);
        JsonGenerator *g=json_generator_new();
        json_generator_set_root(g,n);
        char *s=json_generator_to_data(g,NULL);
        out=strlen(s)+1<MAX_FRAME ? g_strconcat(s,"\n",NULL) : error_reply("result_too_large");
        g_free(s);json_node_free(n);g_object_unref(g);
    }
    g_object_unref(b);
done:
    g_object_unref(p);return out;
}
static int private_dir(const char *path)
{
    struct stat st;
    char *resolved=path ? realpath(path,NULL) : NULL;
    int ok=resolved && !strcmp(path,resolved) && lstat(path,&st)==0 &&
        S_ISDIR(st.st_mode) && st.st_uid==geteuid() && (st.st_mode&0777)==0700;
    free(resolved);return ok;
}
struct listener {
    int fd;
    struct sockaddr_un addr;
    struct stat identity;
    int owned;
};
static void listener_close(struct listener *l)
{
    struct stat now;
    if (l->fd>=0) close(l->fd);
    if (l->owned && lstat(l->addr.sun_path,&now)==0 && S_ISSOCK(now.st_mode)
        && now.st_uid==geteuid() && now.st_dev==l->identity.st_dev && now.st_ino==l->identity.st_ino)
        unlink(l->addr.sun_path);
}
static int listener_open(struct listener *l,const char *runtime)
{
    l->addr.sun_family=AF_UNIX;
    int n=snprintf(l->addr.sun_path,sizeof(l->addr.sun_path),"%s/%s",runtime,SOCKET_LEAF);
    if (n<0 || (size_t)n>=sizeof(l->addr.sun_path)) return -1;
    l->fd=socket(AF_UNIX,SOCK_STREAM|SOCK_NONBLOCK|SOCK_CLOEXEC,0);
    if (l->fd<0) return -1;
    mode_t old=umask(0177);
    int rc=bind(l->fd,(struct sockaddr *)&l->addr,sizeof(l->addr));
    umask(old);
    if (rc<0) return -1; /* never unlink an existing socket */
    if (lstat(l->addr.sun_path,&l->identity)<0 || !S_ISSOCK(l->identity.st_mode)
        || l->identity.st_uid!=geteuid()) return -1;
    l->owned=1;
    if ((l->identity.st_mode&0777)!=0600 || listen(l->fd,8)<0) return -1;
    return 0;
}
struct client {
    int fd;
    gint64 deadline;
    size_t used, sent;
    char input[MAX_FRAME];
    char *reply;
};
static void client_close(struct client *c)
{
    if(c->fd>=0) close(c->fd);
    g_free(c->reply);memset(c,0,sizeof(*c));c->fd=-1;
}
static void client_accept(struct listener *l,struct client *c)
{
    int fd=accept4(l->fd,NULL,NULL,SOCK_NONBLOCK|SOCK_CLOEXEC);
    if(fd<0) return;
    struct ucred peer;socklen_t size=sizeof(peer);
    if(getsockopt(fd,SOL_SOCKET,SO_PEERCRED,&peer,&size)<0 || size!=sizeof(peer)
       || peer.uid!=geteuid()) {close(fd);return;}
    c->fd=fd;c->deadline=g_get_monotonic_time()+CLIENT_MS*1000;
}
static void client_step(struct client *c,struct engine *e)
{
    if(c->fd<0) return;
    if(g_get_monotonic_time()>=c->deadline) {client_close(c);return;}
    if(!c->reply) {
        ssize_t n=recv(c->fd,c->input+c->used,sizeof(c->input)-c->used,0);
        if(n==0) {client_close(c);return;}
        if(n<0) {if(errno!=EAGAIN && errno!=EWOULDBLOCK && errno!=EINTR) client_close(c);return;}
        c->used+=(size_t)n;
        char *nl=memchr(c->input,'\n',c->used);
        if(nl) c->reply=(size_t)(nl-c->input)+1==c->used ? handle(e,c->input,(size_t)(nl-c->input)) : error_reply("invalid_frame");
        else if(c->used==sizeof(c->input)) c->reply=error_reply("frame_too_large");
    }
    if(c->reply) {
        size_t remaining=strlen(c->reply)-c->sent;
        ssize_t n=send(c->fd,c->reply+c->sent,remaining,MSG_NOSIGNAL);
        if(n>0) c->sent+=(size_t)n;
        else if(n<0 && errno!=EAGAIN && errno!=EWOULDBLOCK && errno!=EINTR) {client_close(c);return;}
        if(c->sent==strlen(c->reply)) client_close(c);
    }
}
int main(int argc,char **argv)
{
    int javascript=0;
#ifdef NURASOIE_JS1_QUALIFICATION
    /* This binary is deliberately not the ordinary launchable backend.
     * Run only with controlled fixtures in a separately isolated container.
     * A private profile alone is not a security sandbox. */
    if(argc!=2 || strcmp(argv[1],"--headless-js1-test")) return 2;
    int headless=1;
    javascript=1;
#else
    int headless=argc==2 && !strcmp(argv[1],"--headless-test");
    if(argc!=1 && !headless) return 2;
#endif
    const char *runtime=getenv("XDG_RUNTIME_DIR");
    if(!private_dir(runtime)) {fputs("Unsafe Soie runtime directory\n",stderr);return 2;}
    struct listener l={.fd=-1};
    if(listener_open(&l,runtime)<0) {perror("Soie control socket");listener_close(&l);return 2;}
    char *profile=g_build_filename(runtime,"nura-soie-profile",NULL);
    if((mkdir(profile,0700)<0 && errno!=EEXIST) || !private_dir(profile)) {
        fputs("Unsafe Soie profile directory\n",stderr);g_free(profile);listener_close(&l);return 2;
    }
    setenv("HOME",profile,1);setenv("XDG_CONFIG_HOME",profile,1);
    setenv("XDG_CACHE_HOME",profile,1);setenv("XDG_DATA_HOME",profile,1);
    setenv("XDG_STATE_HOME",profile,1);g_free(profile);
    struct sigaction action={.sa_handler=quit_signal};
    sigemptyset(&action.sa_mask);sigaction(SIGTERM,&action,NULL);sigaction(SIGINT,&action,NULL);
    int fetch=shell_init();
    if(fetch<0) {listener_close(&l);return 2;}
    if(javascript && !soie_ext_get(SOIE_EXT_SCRIPT,0)) {
        fputs("Soie script extension unavailable\n",stderr);
        listener_close(&l);return 2;
    }
    struct engine e={.javascript=javascript};
    if(!headless && !(e.surface=ns_surface_open(640,480))) {listener_close(&l);return 2;}
    e.tabs[0]=tab_new(e.javascript);e.count=1;activate(&e,0);
    struct client c={.fd=-1};
    int result=0;
    while(!stopping) {
        int delay=100;
        for(unsigned i=0;i<e.count;++i) {
            int repaint=0;
            int next=shell_tick(e.tabs[i]->page,&repaint);
            if(next>=0 && next<delay) delay=next;
            if(repaint && i==e.active && e.surface) ns_surface_invalidate(e.surface);
        }
        if(!e.initial_ready && !loading(e.tabs[0])
           && (!e.surface || ns_surface_commits(e.surface)>0)) e.initial_ready=1;
        if(e.surface) {
            const char *title=e.tabs[e.active]->title;
            if (g_strcmp0(title,e.surface_title)) {
                ns_surface_title(e.surface,title);
                g_free(e.surface_title);e.surface_title=g_strdup(title);
            }
            int next=ns_surface_timeout_ms(e.surface);
            if(next>=0 && next<delay) delay=next;
            int rc=ns_surface_dispatch(e.surface);
            if(rc) {result=rc<0 ? 1 : 0;break;}
        }
        struct pollfd fds[]={
            {.fd=fetch,.events=POLLIN},
            {.fd=e.surface ? ns_surface_fd(e.surface) : -1,.events=POLLIN},
            {.fd=c.fd<0 ? l.fd : -1,.events=POLLIN},
            {.fd=c.fd,.events=c.reply ? POLLOUT : POLLIN}
        };
        if(poll(fds,4,delay)<0 && errno!=EINTR) {result=1;break;}
        if(c.fd<0 && (fds[2].revents&POLLIN)) client_accept(&l,&c);
        client_step(&c,&e);
    }
    client_close(&c);listener_close(&l);g_free(e.surface_title);
    if(e.surface) {ns_surface_set_shell(e.surface,NULL,1);ns_surface_close(e.surface);}
    for(unsigned i=0;i<e.count;++i) tab_free(e.tabs[i]);
    return result;
}
