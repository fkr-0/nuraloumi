/* SPDX-License-Identifier: MIT */
#include <nurabrowser/contract.h>
#include "../startup.h"
#include "../url.h"
#include "../state.h"

#include <fcntl.h>
#include <glib/gstdio.h>
#include <sys/stat.h>
#include <unistd.h>

/* The helpers are test-only; the real WPE headers deliberately omit them. */
#ifndef NAV_TEST_WPE_WEBKIT_H
WebKitWebView *fake_webkit_view_new(void);
void fake_webkit_set_title(WebKitWebView *view, const gchar *title);
void fake_webkit_finish_load(WebKitWebView *view);
void fake_webkit_fail_load(WebKitWebView *view);
guint fake_webkit_reload_count(WebKitWebView *view);
#endif

static void
test_urls(void)
{
    const char *good[] = {
        "http://example.com/", "https://example.org/path?a=1&b=2#top",
        "HTTPS://EXAMPLE.COM/ok", "http://127.0.0.1:8080/",
        "https://[::1]:443/a%20b"
    };
    const char *bad[] = {
        "", "x", "example.com", "/relative", "//example.com",
        "javascript:alert(1)", "file:///etc/passwd", "data:text/plain,hi",
        "about:blank", "ftp://foo/", "https:evil.com", "https:///no-host",
        "http://user:pass@example.com", "http://user@example.com",
        "https://example.com@evil.test", "http://example.com\\@evil.test",
        "http://exa%6dple.com/", "https://example.com:0/",
        "https://example.com:99999/", "https://example.com:foo/",
        "https://example.com:/", "https://[::1]:/",
        "https://./", "https://foo..bar/", "https://foo bar/",
        "https://-bad.com/", "https://bad-.com/",
        "https://example.com/%0aBAD", "https://example.com/?x=%0D",
        "https://example.com/?x=%00", "https://example.com/\r\nHost:x",
        "https://example.com/\tbad", "https://example.com/#a b",
    };
    for (guint i = 0; i < G_N_ELEMENTS(good); i++) {
        char *normalized = NULL;
        GError *error = NULL;
        g_assert_true(nurabrowser_nav_normalize_url(good[i], &normalized, &error));
        g_assert_no_error(error);
        g_assert_nonnull(normalized);
        g_assert_cmpint(strlen(normalized), >, 7);
        g_free(normalized);
    }
    for (guint i = 0; i < G_N_ELEMENTS(bad); i++) {
        char *normalized = NULL;
        GError *error = NULL;
        gboolean ok = nurabrowser_nav_normalize_url(bad[i], &normalized, &error);
        if (ok)
            g_error("Unexpected URL acceptance: %s", bad[i]);
        g_assert_error(error, G_IO_ERROR, G_IO_ERROR_INVALID_ARGUMENT);
        g_assert_null(normalized);
        g_assert_cmpuint(strlen(error->message), <=, 160);
        g_clear_error(&error);
    }
    char *long_url = g_malloc0(9000);
    strcpy(long_url, "https://example.com/");
    memset(long_url + strlen(long_url), 'a', 8500);
    GError *error = NULL;
    char *normalized = NULL;
    g_assert_false(nurabrowser_nav_normalize_url(long_url, &normalized, &error));
    g_assert_error(error, G_IO_ERROR, G_IO_ERROR_INVALID_ARGUMENT);
    g_clear_error(&error);
    g_free(long_url);
    g_assert_false(nurabrowser_nav_normalize_url(NULL, &normalized, &error));
    g_assert_error(error, G_IO_ERROR, G_IO_ERROR_INVALID_ARGUMENT);
    g_clear_error(&error);
}

static char *new_dir(void);
static void remove_dir(char *dir);
static char *dispatch(NuraBrowserContext *ctx, const char *cmd, const char *arg);
static void dispatch_fails(NuraBrowserContext *ctx, const char *cmd,
                           const char *arg, GIOErrorEnum expected);

static void
test_real_tab_views_and_persistent_bookmark_dispatch(void)
{
    char *dir = new_dir();
    WebKitWebView *original = fake_webkit_view_new();
    NuraBrowserContext ctx = { original, NULL, dir };
    nurabrowser_nav_attach(&ctx);
    g_free(dispatch(&ctx, "open", "https://example.org/first"));
    g_free(dispatch(&ctx, "bookmark-toggle", NULL));
    char *response = dispatch(&ctx, "bookmarks", NULL);
    g_assert_nonnull(strstr(response, "\"total\":1"));
    g_assert_nonnull(strstr(response, "https://example.org/first"));
    g_free(response);
    dispatch_fails(&ctx, "tab-select", "25", G_IO_ERROR_INVALID_ARGUMENT);
    dispatch_fails(&ctx, "bookmarks", "9", G_IO_ERROR_INVALID_ARGUMENT);

    g_free(dispatch(&ctx, "tab-new", NULL));
    g_assert_true(ctx.view != original);
    g_free(dispatch(&ctx, "open", "https://example.org/second"));
    response = dispatch(&ctx, "tabs", NULL);
    g_assert_nonnull(strstr(response, "\"active\":1"));
    g_assert_nonnull(strstr(response, "https://example.org/first"));
    g_assert_nonnull(strstr(response, "https://example.org/second"));
    g_free(response);
    g_free(dispatch(&ctx, "tab-select", "0"));
    g_assert_true(ctx.view == original);
    response = dispatch(&ctx, "uri", NULL);
    g_assert_nonnull(strstr(response, "https://example.org/first"));
    g_assert_nonnull(strstr(response, "\"bookmarked\":true"));
    g_free(response);
    g_free(dispatch(&ctx, "tab-close", "1"));
    response = dispatch(&ctx, "tabs", NULL);
    g_assert_nonnull(strstr(response, "\"active\":0"));
    g_assert_null(strstr(response, "https://example.org/second"));
    g_free(response);
    dispatch_fails(&ctx, "tab-close", "0", G_IO_ERROR_FAILED);
    nurabrowser_nav_shutdown(&ctx);
    g_object_unref(ctx.view);

    /* Durable bookmark survives a newly constructed WebView. */
    ctx.view = fake_webkit_view_new();
    nurabrowser_nav_attach(&ctx);
    response = dispatch(&ctx, "bookmarks", NULL);
    g_assert_nonnull(strstr(response, "\"total\":1"));
    g_assert_nonnull(strstr(response, "https://example.org/first"));
    g_free(response);
    g_free(dispatch(&ctx, "bookmark-toggle", NULL));
    response = dispatch(&ctx, "bookmarks", NULL);
    g_assert_nonnull(strstr(response, "\"total\":0"));
    g_free(response);
    nurabrowser_nav_shutdown(&ctx);
    g_object_unref(ctx.view);
    g_autofree char *bookmark_file = g_build_filename(dir, "bookmarks.v1", NULL);
    g_assert_cmpint(g_unlink(bookmark_file), ==, 0);
    remove_dir(dir);
}

static char *
new_dir(void)
{
    GError *error = NULL;
    char *dir = g_dir_make_tmp("nura-nav-XXXXXX", &error);
    g_assert_no_error(error);
    g_assert_nonnull(dir);
    g_assert_cmpint(g_chmod(dir, 0700), ==, 0);
    return dir;
}

static void
remove_dir(char *dir)
{
    char *state = g_build_filename(dir, "navigation-state.v1", NULL);
    g_unlink(state);
    g_free(state);
    g_assert_cmpint(g_rmdir(dir), ==, 0);
    g_free(dir);
}

static char *
dispatch(NuraBrowserContext *ctx, const char *cmd, const char *arg)
{
    char *response = NULL;
    GError *error = NULL;
    g_assert_true(nurabrowser_nav_dispatch(ctx, cmd, arg, &response, &error));
    g_assert_no_error(error);
    g_assert_nonnull(response);
    g_assert_true(g_str_has_prefix(response, "{\"command\":"));
    return response;
}

static void
dispatch_fails(NuraBrowserContext *ctx, const char *cmd, const char *arg,
               GIOErrorEnum expected)
{
    /* Output parameters are caller-uninitialized or NULL; verify even a
     * non-NULL sentinel gets cleared, without leaking caller-owned memory. */
    char *response = (char *)"sentinel";
    GError *error = NULL;
    g_assert_false(nurabrowser_nav_dispatch(ctx, cmd, arg, &response, &error));
    g_assert_null(response);
    g_assert_error(error, G_IO_ERROR, (int)expected);
    g_assert_cmpuint(strlen(error->message), <=, 160);
    g_clear_error(&error);
}

static void
test_dispatch(void)
{
    char *dir = new_dir();
    WebKitWebView *view = fake_webkit_view_new();
    NuraBrowserContext ctx = { view, NULL, dir };
    char *result;

    dispatch_fails(&ctx, "uri", NULL, G_IO_ERROR_FAILED);
    nurabrowser_nav_attach(&ctx);
    nurabrowser_nav_attach(&ctx); /* idempotent */
    result = dispatch(&ctx, "uri", NULL);
    g_assert_nonnull(strstr(result, "\"uri\":\"\""));
    g_free(result);
    dispatch_fails(&ctx, "back", NULL, G_IO_ERROR_FAILED);
    dispatch_fails(&ctx, "forward", NULL, G_IO_ERROR_FAILED);
    dispatch_fails(&ctx, "reload", NULL, G_IO_ERROR_FAILED);
    dispatch_fails(&ctx, "eval", NULL, G_IO_ERROR_NOT_SUPPORTED);
    dispatch_fails(&ctx, "stop", "bad", G_IO_ERROR_INVALID_ARGUMENT);
    dispatch_fails(&ctx, "uri", "http://example.com/", G_IO_ERROR_INVALID_ARGUMENT);
    dispatch_fails(&ctx, "open", "file:///etc/passwd", G_IO_ERROR_INVALID_ARGUMENT);
    dispatch_fails(&ctx, "open", "", G_IO_ERROR_INVALID_ARGUMENT);

    WebKitWebView *other = fake_webkit_view_new();
    ctx.view = other;
    dispatch_fails(&ctx, "uri", NULL, G_IO_ERROR_CLOSED);
    ctx.view = view;
    g_object_unref(other);

    result = dispatch(&ctx, "open", "https://example.com/one");
    g_assert_nonnull(strstr(result, "\"uri\":\"https://example.com/one\""));
    g_assert_nonnull(strstr(result, "\"is_loading\":true"));
    g_free(result);
    fake_webkit_set_title(view, "hello\"\nfoo\\bar");
    fake_webkit_finish_load(view);
    result = dispatch(&ctx, "uri", "");
    g_assert_nonnull(strstr(result, "\"title\":\"hello\\\"\\u000afoo\\\\bar\""));
    g_assert_nonnull(strstr(result, "\"is_loading\":false"));
    g_free(result);

    g_free(dispatch(&ctx, "open", "https://example.com/two"));
    result = dispatch(&ctx, "back", NULL);
    g_assert_nonnull(strstr(result, "\"uri\":\"https://example.com/one\""));
    g_assert_nonnull(strstr(result, "\"can_go_forward\":true"));
    g_free(result);
    result = dispatch(&ctx, "forward", NULL);
    g_assert_nonnull(strstr(result, "\"uri\":\"https://example.com/two\""));
    g_assert_nonnull(strstr(result, "\"can_go_back\":true"));
    g_free(result);
    g_free(dispatch(&ctx, "reload", NULL));
    g_assert_cmpuint(fake_webkit_reload_count(view), ==, 1);
    g_free(dispatch(&ctx, "stop", NULL));
    g_assert_false(webkit_web_view_is_loading(view));
    nurabrowser_nav_shutdown(&ctx);
    nurabrowser_nav_shutdown(&ctx); /* idempotent */
    /* If signal handlers survived shutdown this could access freed state. */
    fake_webkit_set_title(view, "safe after shutdown");
    dispatch_fails(&ctx, "uri", NULL, G_IO_ERROR_CLOSED);
    g_object_unref(view);
    remove_dir(dir);
}

static void
test_persistence(void)
{
    char *dir = new_dir();
    WebKitWebView *view = fake_webkit_view_new();
    NuraBrowserContext ctx = { view, NULL, dir };
    nurabrowser_nav_attach(&ctx);
    g_free(dispatch(&ctx, "open", "https://example.com/saved"));
    /* Shutdown flushes pending atomic write, no timer wait. */
    nurabrowser_nav_shutdown(&ctx);
    int fd = nurabrowser_nav_state_open(dir);
    g_assert_cmpint(fd, >=, 0);
    char *saved = nurabrowser_nav_state_read(fd);
    g_assert_cmpstr(saved, ==, "https://example.com/saved");
    g_free(saved);
    close(fd);
    g_object_unref(view);

    view = fake_webkit_view_new();
    ctx.view = view;
    nurabrowser_nav_attach(&ctx);
    g_assert_cmpstr(webkit_web_view_get_uri(view), ==,
                    "https://example.com/saved");
    nurabrowser_nav_shutdown(&ctx);
    g_object_unref(view);

    /* Preloaded engine pages must not be replaced by the restored URL. */
    view = fake_webkit_view_new();
    webkit_web_view_load_uri(view, "https://example.com/engine-preloaded");
    ctx.view = view;
    nurabrowser_nav_attach(&ctx);
    g_assert_cmpstr(webkit_web_view_get_uri(view), ==,
                    "https://example.com/engine-preloaded");
    nurabrowser_nav_shutdown(&ctx);
    g_object_unref(view);
    remove_dir(dir);
}

static void
test_recent_visits_are_bounded_and_independent_of_persistence(void)
{
    char *dir = new_dir();
    WebKitWebView *view = fake_webkit_view_new();
    NuraBrowserContext ctx = { view, NULL, dir };
    nurabrowser_nav_attach(&ctx);

    char *result = dispatch(&ctx, "recent", NULL);
    g_assert_nonnull(strstr(result, "\"entries\":[]"));
    g_assert_nonnull(strstr(result, "\"count\":0"));
    g_free(result);
    dispatch_fails(&ctx, "recent", "unexpected", G_IO_ERROR_INVALID_ARGUMENT);

    g_free(dispatch(&ctx, "open", "https://example.org/one"));
    g_free(dispatch(&ctx, "open", "https://example.org/two"));
    g_free(dispatch(&ctx, "open", "https://example.org/one"));
    result = dispatch(&ctx, "recent", NULL);
    g_assert_nonnull(strstr(result,
        "\"entries\":[\"https://example.org/one\",\"https://example.org/two\"]"));
    g_assert_nonnull(strstr(result, "\"count\":2"));
    g_free(result);

    for (int i = 0; i < 15; i++) {
        char *uri = g_strdup_printf("https://example.org/page-%d", i);
        g_free(dispatch(&ctx, "open", uri));
        g_free(uri);
    }
    result = dispatch(&ctx, "recent", NULL);
    g_assert_nonnull(strstr(result, "\"count\":8"));
    g_assert_nonnull(strstr(result, "\"entries\":[\"https://example.org/page-14\""));
    g_assert_null(strstr(result, "page-0\""));
    g_free(result);
    webkit_web_view_load_uri(view, "about:blank");
    result = dispatch(&ctx, "recent", NULL);
    g_assert_nonnull(strstr(result, "\"count\":8"));
    g_assert_null(strstr(result, "about:blank"));
    g_free(result);
    nurabrowser_nav_shutdown(&ctx);

    /* The privacy-sensitive recent list is memory-only, unlike the single
     * committed resume URL; no stale state crosses a new WebView. */
    WebKitWebView *next = fake_webkit_view_new();
    ctx.view = next;
    nurabrowser_nav_attach(&ctx);
    result = dispatch(&ctx, "recent", NULL);
    g_assert_nonnull(strstr(result, "\"count\":1"));
    g_free(result);
    nurabrowser_nav_shutdown(&ctx);
    g_object_unref(next);
    g_object_unref(view);
    remove_dir(dir);
}

static void
test_corrupt_and_symlink_state(void)
{
    char *dir = new_dir();
    char *target = g_build_filename(dir, "target", NULL);
    char *link = g_build_filename(dir, "navigation-state.v1", NULL);
    g_assert_true(g_file_set_contents(target, "do-not-touch", -1, NULL));
    g_assert_cmpint(symlink("target", link), ==, 0);
    int fd = nurabrowser_nav_state_open(dir);
    g_assert_cmpint(fd, >=, 0);
    g_assert_null(nurabrowser_nav_state_read(fd));
    g_assert_true(nurabrowser_nav_state_write(fd, "https://example.com/safe"));
    char *text = NULL;
    g_assert_true(g_file_get_contents(target, &text, NULL, NULL));
    g_assert_cmpstr(text, ==, "do-not-touch");
    g_free(text);
    char *saved = nurabrowser_nav_state_read(fd);
    g_assert_cmpstr(saved, ==, "https://example.com/safe");
    g_free(saved);
    close(fd);
    g_assert_cmpint(g_unlink(link), ==, 0);
    g_assert_true(g_file_set_contents(link, "NURABROWSER_STATE_V1\nfile:///etc/passwd\n",
                                      -1, NULL));
    fd = nurabrowser_nav_state_open(dir);
    g_assert_cmpint(fd, >=, 0);
    g_assert_null(nurabrowser_nav_state_read(fd));
    close(fd);
    g_assert_cmpint(g_unlink(link), ==, 0);
    g_assert_cmpint(g_unlink(target), ==, 0);
    g_free(target);
    g_free(link);
    remove_dir(dir);
}

static void
test_state_directory_security(void)
{
    char *dir = new_dir();
    char *alias = g_strconcat(dir, "-alias", NULL);
    g_assert_cmpint(symlink(dir, alias), ==, 0);
    g_assert_cmpint(nurabrowser_nav_state_open(alias), ==, -1);
    g_assert_cmpint(g_chmod(dir, 0755), ==, 0);
    g_assert_cmpint(nurabrowser_nav_state_open(dir), ==, -1);
    g_assert_cmpint(g_chmod(dir, 0700), ==, 0);
    g_assert_cmpint(g_unlink(alias), ==, 0);
    g_free(alias);
    remove_dir(dir);
}

typedef struct { NuraBrowserContext *ctx; gboolean denied; } ThreadCase;
static gpointer
foreign_thread(gpointer data)
{
    ThreadCase *t = data;
    char *response = NULL;
    GError *error = NULL;
    t->denied = !nurabrowser_nav_dispatch(t->ctx, "uri", NULL, &response, &error) &&
                error && error->code == G_IO_ERROR_FAILED && !response;
    g_clear_error(&error);
    g_free(response);
    return NULL;
}
static void
test_foreign_thread(void)
{
    char *dir = new_dir();
    WebKitWebView *view = fake_webkit_view_new();
    NuraBrowserContext ctx = { view, NULL, dir };
    nurabrowser_nav_attach(&ctx);
    ThreadCase t = { &ctx, FALSE };
    GThread *thread = g_thread_new("foreign-ipc", foreign_thread, &t);
    g_thread_join(thread);
    g_assert_true(t.denied);
    nurabrowser_nav_shutdown(&ctx);
    g_object_unref(view);
    remove_dir(dir);
}

static void
test_initial_precedence_and_per_view_status(void)
{
    char *dir = new_dir();
    int fd = nurabrowser_nav_state_open(dir);
    g_assert_cmpint(fd, >=, 0);
    nurabrowser_nav_state_write(fd, "https://example.com/restored");
    close(fd);
    WebKitWebView *view = fake_webkit_view_new();
    NuraBrowserContext ctx = { view, NULL, dir };
    nurabrowser_nav_attach_initial(&ctx, "about:blank");
    g_assert_cmpstr(webkit_web_view_get_uri(view), ==, "about:blank");
    g_assert_false(webkit_web_view_can_go_back(view)); /* no hidden restore */
    char *reply = dispatch(&ctx, "uri", NULL);
    g_assert_nonnull(strstr(reply, "\"initial_load\":\"pending\""));
    g_free(reply);
    g_assert_false(nurabrowser_nav_active_load_succeeded(&ctx));
    g_assert_false(nurabrowser_nav_initial_load_succeeded(&ctx));
    fake_webkit_fail_load(view);
    reply = dispatch(&ctx, "uri", NULL);
    g_assert_nonnull(strstr(reply, "\"initial_load\":\"failed\""));
    g_assert_nonnull(strstr(reply, "\"load_status\":\"failed\""));
    g_free(reply);
    g_assert_false(nurabrowser_nav_active_load_succeeded(&ctx));
    g_free(dispatch(&ctx, "open", "https://example.com/later"));
    fake_webkit_finish_load(view);
    g_assert_true(nurabrowser_nav_active_load_succeeded(&ctx));
    g_assert_false(nurabrowser_nav_initial_load_succeeded(&ctx));
    reply = dispatch(&ctx, "uri", NULL);
    g_assert_nonnull(strstr(reply, "\"initial_load\":\"failed\""));
    g_assert_nonnull(strstr(reply, "\"load_status\":\"finished\""));
    g_free(reply);
    g_object_ref(view); /* keep original fixture reference across tab switch */
    g_free(dispatch(&ctx, "tab-new", NULL));
    WebKitWebView *other = ctx.view;
    g_assert_false(nurabrowser_nav_active_load_succeeded(&ctx));
    g_free(dispatch(&ctx, "tab-select", "0"));
    nurabrowser_nav_view_terminated(&ctx, other); /* background process exit */
    g_assert_true(nurabrowser_nav_active_load_succeeded(&ctx));
    g_free(dispatch(&ctx, "tab-select", "1"));
    g_assert_false(nurabrowser_nav_active_load_succeeded(&ctx));
    nurabrowser_nav_shutdown(&ctx);
    g_object_unref(ctx.view);
    g_object_unref(view);
    /* Restore once when no explicit URI was supplied. */
    view = fake_webkit_view_new();
    ctx.view = view;
    nurabrowser_nav_attach_initial(&ctx, NULL);
    g_assert_cmpstr(webkit_web_view_get_uri(view), ==, "https://example.com/later");
    g_assert_false(webkit_web_view_can_go_back(view));
    fake_webkit_finish_load(view);
    reply = dispatch(&ctx, "uri", NULL);
    g_assert_nonnull(strstr(reply, "\"initial_load\":\"finished\""));
    g_assert_true(nurabrowser_nav_initial_load_succeeded(&ctx));
    g_free(reply);
    nurabrowser_nav_shutdown(&ctx);
    g_object_unref(view);
    remove_dir(dir);
}

static void
test_pending_initial_survives_tab_switch_and_close(void)
{
    char *dir = new_dir();
    int fd = nurabrowser_nav_state_open(dir);
    g_assert_cmpint(fd, >=, 0);
    nurabrowser_nav_state_write(fd, "https://example.com/restored");
    close(fd);
    WebKitWebView *view = fake_webkit_view_new();
    NuraBrowserContext ctx = { view, NULL, dir };
    nurabrowser_nav_attach_initial(&ctx, "https://example.com/explicit");
    g_assert_cmpstr(webkit_web_view_get_uri(view), ==, "https://example.com/explicit");
    g_assert_false(webkit_web_view_can_go_back(view));
    g_free(dispatch(&ctx, "tab-new", NULL));
    fake_webkit_finish_load(ctx.view);
    char *reply = dispatch(&ctx, "uri", NULL);
    g_assert_nonnull(strstr(reply, "\"initial_load\":\"pending\""));
    g_assert_nonnull(strstr(reply, "\"load_status\":\"finished\""));
    g_free(reply);
    g_free(dispatch(&ctx, "tab-close", "0"));
    reply = dispatch(&ctx, "uri", NULL);
    g_assert_nonnull(strstr(reply, "\"initial_load\":\"failed\""));
    g_assert_nonnull(strstr(reply, "\"load_status\":\"finished\""));
    g_free(reply);
    nurabrowser_nav_shutdown(&ctx);
    g_object_unref(ctx.view);
    remove_dir(dir);
}

/* Ordinary tab close and browser shutdown cancel unfinished navigation,
 * and a new session can load a page using the same private state directory. */
static void
test_close_and_relaunch(void)
{
    char *dir = new_dir();
    NuraBrowserContext ctx = { fake_webkit_view_new(), NULL, dir };
    nurabrowser_nav_attach_initial(&ctx, "https://example.com/first");
    fake_webkit_finish_load(ctx.view);
    g_assert_true(nurabrowser_nav_initial_load_succeeded(&ctx));
    g_free(dispatch(&ctx, "tab-new", NULL));
    g_autoptr(GObject) closing = g_object_ref(G_OBJECT(ctx.view));
    g_assert_true(webkit_web_view_is_loading(ctx.view));
    g_free(dispatch(&ctx, "tab-close", "1"));
    g_assert_false(webkit_web_view_is_loading((WebKitWebView *)closing));
    g_free(dispatch(&ctx, "open", "https://example.com/next"));
    g_assert_true(webkit_web_view_is_loading(ctx.view));
    nurabrowser_nav_shutdown(&ctx);
    g_assert_false(webkit_web_view_is_loading(ctx.view));
    g_clear_object(&ctx.view);
    ctx.view = fake_webkit_view_new();
    nurabrowser_nav_attach_initial(&ctx, NULL);
    g_assert_cmpstr(webkit_web_view_get_uri(ctx.view), ==, "https://example.com/next");
    fake_webkit_finish_load(ctx.view);
    g_assert_true(nurabrowser_nav_initial_load_succeeded(&ctx));
    nurabrowser_nav_shutdown(&ctx);
    g_clear_object(&ctx.view);
    remove_dir(dir);
}

int
main(int argc, char **argv)
{
    g_test_init(&argc, &argv, NULL);
    g_test_add_func("/nav/url/strict", test_urls);
    g_test_add_func("/nav/dispatch/stateful", test_dispatch);
    g_test_add_func("/nav/dispatch/tabs-bookmarks", test_real_tab_views_and_persistent_bookmark_dispatch);
    g_test_add_func("/nav/dispatch/recent-bounded", test_recent_visits_are_bounded_and_independent_of_persistence);
    g_test_add_func("/nav/state/restart", test_persistence);
    g_test_add_func("/nav/state/symlink-corrupt", test_corrupt_and_symlink_state);
    g_test_add_func("/nav/state/dir-permissions", test_state_directory_security);
    g_test_add_func("/nav/dispatch/foreign-thread", test_foreign_thread);
    g_test_add_func("/nav/startup/precedence-per-view", test_initial_precedence_and_per_view_status);
    g_test_add_func("/nav/startup/pending-initial-close", test_pending_initial_survives_tab_switch_and_close);
    g_test_add_func("/nav/lifecycle/close-relaunch", test_close_and_relaunch);
    return g_test_run();
}
