/* SPDX-License-Identifier: MIT */
#define _POSIX_C_SOURCE 200809L
#include "surface.h"
#include "shell.h"
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/resource.h>
static long ms(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec*1000L+t.tv_nsec/1000000L;
}
int main(void)
{
    int fd=shell_init();
    if(fd<0) return 1;
    struct shell *page=shell_new(NULL,NULL,0);
    if(!page) return 2;
    /* This is real Soie HTML parsing/layout/painting, not a fake engine. */
    shell_load_html(page,"<html><body style='background:#e11d48'><h1>SOIE REAL PAGE</h1><input value='' style='width:250px;height:60px'><p>Native pixels</p><div style='height:1400px;background:#1565c0'>Scroll fixture</div></body></html>","about:blank");
    if(ns_surface_open(4097,1)) return 3;
    puts("oversize_rejected=PASS");fflush(stdout);
    struct ns_surface *s=ns_surface_open(640,480);
    if(!s) return 4;
    ns_surface_set_shell(s,page,1);
    long start=ms(),first=-1;
    int result=5,focus=0,input=0,paste=0,repeat=0,scroll=0,scaled=0,oldw=0,oldh=0,oldscale=0;
    size_t last_repeat_len=0;long repeat_changed=0;
    while(ms()-start<20000) {
        int repaint=0;
        shell_tick(page,&repaint);
        if(repaint) ns_surface_invalidate(s);
        int rc=ns_surface_dispatch(s);
        if(rc) {result=6;break;}
        if(first<0 && ns_surface_commits(s)) {
            first=ms()-start;
            printf("first_commit_ms=%ld\n",first);fflush(stdout);
        }
        int w,h,scale;
        ns_surface_size(s,&w,&h,&scale);
        if(ns_surface_commits(s) && (w!=oldw || h!=oldh || scale!=oldscale)) {
            oldw=w;oldh=h;oldscale=scale;
            printf("size=%dx%d scale=%d slot_bytes=%zu\n",w,h,scale,ns_surface_buffer_bytes(s));fflush(stdout);
        }
        const char *field=shell_field(page);
        if(field && !focus) {focus=1;puts("pointer_focus=PASS");fflush(stdout);}
        if(field && !strcmp(field,"nura-input") && !input) {
            input=1;
            printf("input=PASS commits=%llu\n",(unsigned long long)ns_surface_commits(s));fflush(stdout);
        }
        if(input && !paste && field && !strcmp(field,"nura-input plus")) {
            paste=1;puts("clipboard_paste=PASS");fflush(stdout);
        }
        /* The runner checks the actual copied bytes before sending a held x.
         * Ctrl+A selected the input; the repeated character replaces it. */
        if(paste && !repeat && field && field[0]=='x' && strspn(field,"x")==strlen(field)) {
            size_t len=strlen(field);
            if(len!=last_repeat_len) {last_repeat_len=len;repeat_changed=ms();}
            if(len>=2 && ms()-repeat_changed>=700) {
                repeat=1;printf("repeat=PASS length=%zu\n",len);fflush(stdout);
            }
        }
        int scroll_y,page_height,view_height;
        shell_view(page,&scroll_y,&page_height,&view_height);
        if(repeat && !scroll && scroll_y>0) {
            scroll=1;printf("scroll=PASS y=%d page=%d view=%d\n",scroll_y,page_height,view_height);fflush(stdout);
        }
        if(scroll && !scaled && scale==2 && ns_surface_buffer_bytes(s)>=(size_t)w*h*16) {
            scaled=1;puts("scale2=PASS");fflush(stdout);
        }
        if(scaled && scale==1) {
            struct rusage usage;
            if(getrusage(RUSAGE_SELF,&usage)==0)
                printf("max_rss_kib=%ld\n",usage.ru_maxrss);
            puts("scale1_restore=PASS");fflush(stdout);
            result=0;
            struct timespec settle={.tv_sec=0,.tv_nsec=500000000};
            nanosleep(&settle,NULL);
            break;
        }
        struct pollfd p[2]={{.fd=fd,.events=POLLIN},{.fd=ns_surface_fd(s),.events=POLLIN}};
        poll(p,2,20);
    }
    ns_surface_set_shell(s,NULL,1);ns_surface_close(s);shell_free(page);
    return result;
}
