/* SPDX-License-Identifier: MIT */
/* Test-only: exercise real Soie page state with synthetic listener callbacks.
 * No Wayland server, physical input or live clipboard is contacted here.
 * The separate run-headless.sh test exercises the actual compositor. */
#include "surface.c"
#include <assert.h>

static struct shell *page_new(void)
{
    struct shell *page=shell_new(NULL,NULL,0);
    assert(page);
    shell_load_html(page,"<html><body><h1>SOIE REAL PAGE</h1><input value='initial' style='width:250px;height:60px'><div style='height:1400px'>Scroll</div></body></html>","about:blank");
    shell_resize(page,640,480);
    unsigned char *pixels=calloc(640*480,4);
    assert(pixels);
    int repaint=0;
    shell_tick(page,&repaint);
    shell_paint(page,pixels,640*4);
    free(pixels);
    return page;
}

static int scroll_y(struct shell *page)
{
    int y,h,v;
    shell_view(page,&y,&h,&v);
    return y;
}

static void down(struct ns_surface *s,int id,int x,int y)
{
    touch_down(s,NULL,1,1,s->surface,id,wl_fixed_from_int(x),wl_fixed_from_int(y));
}
static void motion(struct ns_surface *s,int id,int x,int y)
{
    touch_motion(s,NULL,2,id,wl_fixed_from_int(x),wl_fixed_from_int(y));
}
static void up(struct ns_surface *s,int id)
{
    touch_up(s,NULL,2,3,id);
}

static int begin_paste(struct ns_surface *s)
{
    int p[2];
    assert(s->paste_fd==-1);
    assert(pipe2(p,O_CLOEXEC|O_NONBLOCK)==0);
    s->paste_fd=p[0];s->paste_page=s->page;
    s->incoming=malloc(MAX_CLIPBOARD+1);
    assert(s->incoming);
    s->incoming_n=0;s->paste_deadline=now_ms()+3000;
    return p[1];
}
static void send_bytes(int fd,const void *data,size_t size)
{
    assert(write(fd,data,size)==(ssize_t)size);
}
static void expect_initial(struct shell *page)
{
    const char *field=shell_field(page);
    assert(field && !strcmp(field,"initial"));
}

int main(void)
{
    assert(shell_init()>=0);
    struct shell *a=page_new(),*b=page_new();
    struct ns_surface s={
        .page=a,.paste_fd=-1,.send_fd=-1,.width=640,.height=480,.scale=1,.zoom=1
    };
    /* Use the same HTML input area as the compositor smoke. */
    assert(!shell_field(a));
    down(&s,1,80,110);
    touch_cancel(&s,NULL);
    up(&s,1);
    assert(!shell_field(a) && !s.touch_active);
    down(&s,2,80,110);
    down(&s,3,80,110);
    up(&s,2);up(&s,3);
    assert(!shell_field(a) && s.touch_contacts==0);
    down(&s,4,80,110);motion(&s,4,180,110);up(&s,4);
    assert(!shell_field(a));
    down(&s,5,80,110);up(&s,5);
    expect_initial(a);
    puts("touch_callback_tap_cancel_multitouch_horizontal=PASS");

    down(&s,6,80,300);motion(&s,6,80,296);motion(&s,6,80,220);
    assert(scroll_y(a)==80);
    touch_cancel(&s,NULL);
    motion(&s,6,80,100);up(&s,6);
    assert(scroll_y(a)==80);
    shell_scroll_to(a,0);
    down(&s,7,80,110);
    ns_surface_set_shell(&s,b,1);
    up(&s,7);
    assert(!shell_field(b));
    ns_surface_set_shell(&s,a,1);
    puts("touch_callback_drag_cancel_tab_switch=PASS");

    /* Use real shell text input. Repeated oversized, malformed and stale
     * transfers must never commit a partial clipboard into the field. */
    shell_click(a,80,110,0);shell_release(a,80,110,0);
    expect_initial(a);
    char chunk[4096];memset(chunk,'q',sizeof(chunk));
    for (unsigned i=0;i<16;i++) {
        int fd=begin_paste(&s);
        for (size_t n=0;n<MAX_CLIPBOARD;n+=sizeof(chunk)) {
            send_bytes(fd,chunk,sizeof(chunk));clipboard_step(&s);
        }
        assert(s.paste_fd>=0 && s.incoming_n==MAX_CLIPBOARD);
        send_bytes(fd,"x",1);clipboard_step(&s);
        assert(s.paste_fd==-1 && !s.incoming);
        close(fd);expect_initial(a);

        fd=begin_paste(&s);
        send_bytes(fd,"a\0b",3);close(fd);
        clipboard_step(&s);clipboard_step(&s);
        assert(s.paste_fd==-1);expect_initial(a);

        fd=begin_paste(&s);
        send_bytes(fd,"stale",5);clipboard_step(&s);
        ns_surface_set_shell(&s,b,1);
        assert(s.paste_fd==-1 && !s.incoming && !s.paste_page);
        assert(write_pipe(fd,"x",1)<0 && errno==EPIPE);
        close(fd);
        assert(!shell_field(b));
        ns_surface_set_shell(&s,a,1);
        expect_initial(a);

        fd=begin_paste(&s);
        s.paste_deadline=now_ms();clipboard_step(&s);
        assert(s.paste_fd==-1);close(fd);expect_initial(a);

        /* Cancelled receiver must not deliver SIGPIPE or leak the transfer. */
        int p[2];assert(pipe2(p,O_CLOEXEC|O_NONBLOCK)==0);
        close(p[0]);s.send_fd=p[1];s.outgoing=strdup("outgoing");
        assert(s.outgoing);s.outgoing_n=8;s.send_deadline=now_ms()+3000;
        clipboard_step(&s);
        assert(s.send_fd==-1 && !s.outgoing);
    }
    puts("clipboard_callback_oversize_nul_tab_deadline_epipe=PASS iterations=16");
    /* A detached page cannot receive any held-key repeats. */
    s.repeat_at=now_ms()+100;s.repeat_rate=25;s.keyboard_focused=true;
    ns_surface_set_shell(&s,b,1);assert(!s.repeat_at);
    ns_surface_set_shell(&s,NULL,1);shell_free(a);shell_free(b);
    puts("repeat_callback_detach=PASS");
    return 0;
}
