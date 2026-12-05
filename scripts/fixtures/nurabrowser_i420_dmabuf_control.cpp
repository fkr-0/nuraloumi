// Real host GPU control: I420 GstGLMemory -> separate page GBM BO -> DMA-BUF
// import in an unshared EGL context. Not a WebKit or SL101 qualification.
#include <epoxy/egl.h>
#include <epoxy/gl.h>
#include <gbm.h>
#include <drm_fourcc.h>
#include <gst/gl/egl/gstgldisplay_egl.h>
#include "NuraGstPresentationTrace.h"
#include <cassert>
#include <cstdio>
#include <fcntl.h>
#include <unistd.h>
#include <array>
#include <algorithm>
#include <vector>

constexpr int width = 64, height = 48;
static GLuint shader(GLenum type, const char* text)
{
    GLuint id=glCreateShader(type);
    glShaderSource(id,1,&text,nullptr); glCompileShader(id);
    GLint ok=0; glGetShaderiv(id, GL_COMPILE_STATUS,&ok);
    if (!ok) { char log[2048]; glGetShaderInfoLog(id,sizeof(log),nullptr,log); std::fprintf(stderr,"%s\n",log); }
    assert(ok); return id;
}
static GLuint program()
{
    auto vs=shader(GL_VERTEX_SHADER,"attribute vec2 p; varying vec2 uv; void main(){ uv=(p+1.0)*0.5; gl_Position=vec4(p,0.,1.); }");
    // Independent BT.601 limited-range oracle; not the WebKit shader.
    auto fs=shader(GL_FRAGMENT_SHADER,
        "precision highp float; varying vec2 uv; uniform sampler2D y,u,v;"
        "void main(){float l=1.16438356*(texture2D(y,uv).r-16.0/255.0);"
        "float a=texture2D(u,uv).r-128.0/255.0;float b=texture2D(v,uv).r-128.0/255.0;"
        "gl_FragColor=vec4(l+1.59602678*b,l-0.39176229*a-0.81296764*b,l+2.01723214*a,1.);}");
    auto p=glCreateProgram(); glAttachShader(p,vs); glAttachShader(p,fs);
    glBindAttribLocation(p,0,"p"); glLinkProgram(p);
    GLint ok=0; glGetProgramiv(p,GL_LINK_STATUS,&ok); assert(ok);
    glDeleteShader(vs); glDeleteShader(fs); return p;
}
static GLuint framebuffer(GLuint tex)
{
    GLuint fbo; glGenFramebuffers(1,&fbo); glBindFramebuffer(GL_FRAMEBUFFER,fbo);
    glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,tex,0);
    assert(glCheckFramebufferStatus(GL_FRAMEBUFFER)==GL_FRAMEBUFFER_COMPLETE);
    return fbo;
}
static GLuint texture()
{
    GLuint tex; glGenTextures(1,&tex); glBindTexture(GL_TEXTURE_2D,tex);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
    return tex;
}
static EGLImageKHR importImage(EGLDisplay display,int fd,int stride,int offset)
{
    const EGLint attr[]={EGL_WIDTH,width,EGL_HEIGHT,height,
        EGL_LINUX_DRM_FOURCC_EXT,DRM_FORMAT_ABGR8888,
        EGL_DMA_BUF_PLANE0_FD_EXT,fd,EGL_DMA_BUF_PLANE0_OFFSET_EXT,offset,
        EGL_DMA_BUF_PLANE0_PITCH_EXT,stride,EGL_NONE};
    auto image=eglCreateImageKHR(display,EGL_NO_CONTEXT,EGL_LINUX_DMA_BUF_EXT,nullptr,attr);
    assert(image!=EGL_NO_IMAGE_KHR); return image;
}
static GLuint imageTexture(EGLImageKHR image)
{
    GLuint tex=texture(); glEGLImageTargetTexture2DOES(GL_TEXTURE_2D,image);
    assert(glGetError()==GL_NO_ERROR); return tex;
}
static NuraPresentation::Pixels pixels(GLuint fbo,const char* stage,unsigned frame)
{
    NuraPresentation::DirectGL gl;
    auto p=NuraPresentation::readRGBA(gl,fbo,0,{0,0,width,height},width,height);
    assert(!strcmp(p.status,"ok") && p.count==width*height);
    std::printf("stage=%s frame=%u fbo=%u nonzero_rgb=%llu sha256=%s\n",stage,frame,p.fbo,
        static_cast<unsigned long long>(p.nonzeroRGB),p.sha256.data());
    return p;
}
static void draw(GLuint p,GstBuffer* sample,GLuint fbo)
{
    glBindFramebuffer(GL_FRAMEBUFFER,fbo); glViewport(0,0,width,height);
    glUseProgram(p);
    const char* names[]={"y","u","v"};
    for (unsigned i=0;i<3;++i) {
        auto* mem=gst_buffer_peek_memory(sample,i);
        assert(gst_is_gl_memory(mem));
        glActiveTexture(GL_TEXTURE0+i);
        glBindTexture(GL_TEXTURE_2D,gst_gl_memory_get_texture_id(GST_GL_MEMORY_CAST(mem)));
        glUniform1i(glGetUniformLocation(p,names[i]),i);
    }
    const GLfloat vertices[]={-1,-1,1,-1,-1,1,1,1};
    glBindBuffer(GL_ARRAY_BUFFER,0); glEnableVertexAttribArray(0);
    glVertexAttribPointer(0,2,GL_FLOAT,GL_FALSE,0,vertices);
    glDrawArrays(GL_TRIANGLE_STRIP,0,4); glDisableVertexAttribArray(0);
    glActiveTexture(GL_TEXTURE0);
    assert(glGetError()==GL_NO_ERROR);
}
int main(int argc,char** argv)
{
    gst_init(&argc,&argv);
    assert(argc==2);
    int drm=open(argv[1],O_RDWR|O_CLOEXEC); assert(drm>=0);
    auto* gbm=gbm_create_device(drm); assert(gbm);
    auto display=eglGetPlatformDisplayEXT(EGL_PLATFORM_GBM_KHR,gbm,nullptr);
    assert(display!=EGL_NO_DISPLAY && eglInitialize(display,nullptr,nullptr));
    auto* extensions=eglQueryString(display,EGL_EXTENSIONS);
    assert(extensions && strstr(extensions,"EGL_EXT_image_dma_buf_import") && strstr(extensions,"EGL_KHR_surfaceless_context"));
    assert(eglBindAPI(EGL_OPENGL_ES_API));
    const EGLint configAttrs[]={EGL_RENDERABLE_TYPE,EGL_OPENGL_ES2_BIT,EGL_SURFACE_TYPE,EGL_DONT_CARE,EGL_NONE};
    EGLConfig config; EGLint n=0;
    assert(eglChooseConfig(display,configAttrs,&config,1,&n)&&n);
    const EGLint contextAttrs[]={EGL_CONTEXT_CLIENT_VERSION,2,EGL_NONE};
    auto producer=eglCreateContext(display,config,EGL_NO_CONTEXT,contextAttrs);
    auto compositor=eglCreateContext(display,config,producer,contextAttrs);
    auto consumer=eglCreateContext(display,config,EGL_NO_CONTEXT,contextAttrs);
    assert(producer!=EGL_NO_CONTEXT && compositor!=EGL_NO_CONTEXT && consumer!=EGL_NO_CONTEXT);
    auto current=[&](EGLContext c){assert(eglMakeCurrent(display,EGL_NO_SURFACE,EGL_NO_SURFACE,c));};
    current(producer);
    std::printf("renderer=%s version=%s backend=%s\n",glGetString(GL_RENDERER),glGetString(GL_VERSION),gbm_device_get_backend_name(gbm));
    assert(!strstr(reinterpret_cast<const char*>(glGetString(GL_RENDERER)),"llvmpipe"));
    auto* glDisplay=gst_gl_display_egl_new_with_egl_display(display);
    auto* wrapped=gst_gl_context_new_wrapped(GST_GL_DISPLAY(glDisplay),reinterpret_cast<guintptr>(producer),GST_GL_PLATFORM_EGL,GST_GL_API_GLES2);
    assert(wrapped && gst_gl_context_activate(wrapped,TRUE));
    GError* error=nullptr; assert(gst_gl_context_fill_info(wrapped,&error));
    auto* allocator=gst_gl_memory_allocator_get_default(wrapped); assert(allocator);
    GstVideoInfo info; gst_video_info_set_format(&info,GST_VIDEO_FORMAT_I420,width,height);
    auto* caps=gst_video_info_to_caps(&info);
    gst_caps_set_features(caps,0,gst_caps_features_new(GST_CAPS_FEATURE_MEMORY_GL_MEMORY,nullptr));
    GLuint planes[3]={texture(),texture(),texture()};
    auto* bo=gbm_bo_create(gbm,width,height,GBM_FORMAT_ABGR8888,GBM_BO_USE_RENDERING|GBM_BO_USE_LINEAR); assert(bo);
    assert(gbm_bo_get_plane_count(bo)==1);
    int stride=gbm_bo_get_stride_for_plane(bo,0), offset=gbm_bo_get_offset(bo,0);
    auto modifier=gbm_bo_get_modifier(bo);
    assert(modifier==DRM_FORMAT_MOD_LINEAR);
    int fd=gbm_bo_get_fd_for_plane(bo,0); assert(fd>=0);
    std::printf("dmabuf fourcc=%08x modifier=%016llx stride=%d offset=%d planes=1 fd=%d\n",
        gbm_bo_get_format(bo),static_cast<unsigned long long>(modifier),stride,offset,fd);
    auto pageImage=importImage(display,fd,stride,offset);
    current(compositor);
    auto pageTex=imageTexture(pageImage),pageFBO=framebuffer(pageTex);
    auto oracleTex=texture();
    glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA,width,height,0,GL_RGBA,GL_UNSIGNED_BYTE,nullptr);
    auto oracleFBO=framebuffer(oracleTex),p=program();
    current(consumer);
    auto consumerImage=importImage(display,fd,stride,offset);
    auto consumerTex=imageTexture(consumerImage),consumerFBO=framebuffer(consumerTex);
    std::array<char,65> previous{};
    for (unsigned frame=0;frame<4;++frame) {
        current(producer);
        auto* buffer=gst_buffer_new();
        for(unsigned i=0;i<3;++i) {
            int w=i?width/2:width,h=i?height/2:height;
            std::vector<uint8_t> data(w*h,i==0?(frame==0?16:frame==1?100:170):128);
            if (frame==3 && i==0) for(int y=0;y<h;++y) for(int x=0;x<w/2;++x) data[y*w+x]=40;
            if (frame==3 && i==1) std::fill(data.begin(),data.end(),96);
            if (frame==3 && i==2) std::fill(data.begin(),data.end(),160);
            glBindTexture(GL_TEXTURE_2D,planes[i]); glPixelStorei(GL_UNPACK_ALIGNMENT,1);
            glTexImage2D(GL_TEXTURE_2D,0,GL_LUMINANCE,w,h,0,GL_LUMINANCE,GL_UNSIGNED_BYTE,data.data());
            auto* params=gst_gl_video_allocation_params_new_wrapped_texture(wrapped,nullptr,&info,i,nullptr,GST_GL_TEXTURE_TARGET_2D,GST_GL_LUMINANCE,planes[i],nullptr,nullptr);
            assert(params);
            auto* memory=gst_gl_base_memory_alloc(GST_GL_BASE_MEMORY_ALLOCATOR(allocator),reinterpret_cast<GstGLAllocationParams*>(params));
            gst_gl_allocation_params_free(reinterpret_cast<GstGLAllocationParams*>(params));
            assert(memory);gst_buffer_append_memory(buffer,GST_MEMORY_CAST(memory));
        }
        GST_BUFFER_PTS(buffer)=frame*GST_SECOND/24;
        auto* sample=gst_sample_new(buffer,caps,nullptr,nullptr);
        // Deliberately non-default state: verify the fallback is observational.
        GLint maxAttribs=0; glGetIntegerv(GL_MAX_VERTEX_ATTRIBS,&maxAttribs);
        GLuint attr=maxAttribs-1, sentinel=0;
        glGenBuffers(1,&sentinel); glBindBuffer(GL_ARRAY_BUFFER,sentinel);
        const GLfloat sentinelData[16]={};
        glBufferData(GL_ARRAY_BUFFER,sizeof(sentinelData),sentinelData,GL_STATIC_DRAW);
        glVertexAttribPointer(attr,3,GL_FLOAT,GL_TRUE,12,reinterpret_cast<void*>(4));
        glEnableVertexAttribArray(attr);
        glUseProgram(p); glActiveTexture(GL_TEXTURE1); glBindTexture(GL_TEXTURE_2D,planes[1]);
        glViewport(2,3,10,11); glColorMask(GL_FALSE,GL_TRUE,GL_FALSE,GL_TRUE);
        glEnable(GL_BLEND);glEnable(GL_SCISSOR_TEST);
        auto& gstGL=*wrapped->gl_vtable;
        for (unsigned i=0;i<3;++i) {
            auto result=NuraPresentation::sampleLuminance(gstGL,planes[i],i?width/2:width,i?height/2:height);
            unsigned expectedMin=i?(frame==3?(i==1?96:160):128):(frame==0?16:frame==1?100:frame==2?170:40);
            unsigned expectedMax=i?expectedMin:(frame==3?170:expectedMin);
            assert(!strcmp(result.status,"ok") && result.minRed==expectedMin && result.maxRed==expectedMax);
        }
        GLint active=0, bound=0, actualProgram=0, vp[4], ab=0, av=0, af=0, pack=0;
        GLboolean mask[4]; void* ptr=nullptr;
        glGetIntegerv(GL_ACTIVE_TEXTURE,&active);glGetIntegerv(GL_TEXTURE_BINDING_2D,&bound);
        glGetIntegerv(GL_CURRENT_PROGRAM,&actualProgram);glGetIntegerv(GL_VIEWPORT,vp);
        glGetIntegerv(GL_ARRAY_BUFFER_BINDING,&ab);glGetIntegerv(GL_PACK_ALIGNMENT,&pack);
        glGetVertexAttribiv(attr,GL_VERTEX_ATTRIB_ARRAY_ENABLED,&av);
        glGetVertexAttribiv(attr,GL_VERTEX_ATTRIB_ARRAY_BUFFER_BINDING,&af);
        glGetVertexAttribPointerv(attr,GL_VERTEX_ATTRIB_ARRAY_POINTER,&ptr);glGetBooleanv(GL_COLOR_WRITEMASK,mask);
        assert(active==GL_TEXTURE1 && bound==static_cast<GLint>(planes[1]) && actualProgram==static_cast<GLint>(p));
        assert(vp[0]==2 && vp[1]==3 && vp[2]==10 && vp[3]==11 && pack==4);
        assert(ab==static_cast<GLint>(sentinel) && af==ab && av && ptr==reinterpret_cast<void*>(4));
        assert(!mask[0]&&mask[1]&&!mask[2]&&mask[3] && glIsEnabled(GL_BLEND) && glIsEnabled(GL_SCISSOR_TEST));
        glDisableVertexAttribArray(attr);glBindBuffer(GL_ARRAY_BUFFER,0);glVertexAttribPointer(attr,4,GL_FLOAT,GL_FALSE,0,nullptr);
        glDeleteBuffers(1,&sentinel);glUseProgram(0);glActiveTexture(GL_TEXTURE0);
        glColorMask(GL_TRUE,GL_TRUE,GL_TRUE,GL_TRUE);glDisable(GL_BLEND);glDisable(GL_SCISSOR_TEST);
        std::printf("stage=plane_oracle_and_state frame=%u result=pass\n",frame);
        // Trace original GstGLMemory with the actual luminance fallback.
        auto nonce=NuraPresentation::traceSample(sample); assert(nonce);
        glFinish(); // explicitly a diagnostic CPU wait, not a native fence claim.
        current(compositor);
        draw(p,buffer,oracleFBO);
        auto source=pixels(oracleFBO,"sampled_i420_oracle",frame);
        assert(source.nonzeroRGB==(frame?width*height:0));
        if(frame) assert(source.sha256!=previous);
        previous=source.sha256;
        draw(p,buffer,pageFBO);
        if(frame==2) { // deliberately black page while source is nonblack.
            glClearColor(0,0,0,1);glClear(GL_COLOR_BUFFER_BIT);
        }
        auto page=pixels(pageFBO,"page_export",frame);
        assert((source.sha256==page.sha256)==(frame!=2));
        if(frame==2) assert(page.nonzeroRGB==0);
        auto sync=eglCreateSyncKHR(display,EGL_SYNC_FENCE_KHR,nullptr);assert(sync!=EGL_NO_SYNC_KHR);
        auto waited=eglClientWaitSyncKHR(display,sync,EGL_SYNC_FLUSH_COMMANDS_BIT_KHR,1000000000ULL);
        assert(waited==EGL_CONDITION_SATISFIED_KHR);eglDestroySyncKHR(display,sync);
        std::printf("stage=sync frame=%u mechanism=egl_fence_client_wait no_exported_fence=1\n",frame);
        current(consumer);
        auto imported=pixels(consumerFBO,"independent_dmabuf_import",frame);
        assert(imported.sha256==page.sha256);
        current(producer);
        gst_sample_unref(sample);gst_buffer_unref(buffer);
    }
    gst_caps_unref(caps);gst_object_unref(allocator);
    gst_gl_context_activate(wrapped,FALSE);gst_object_unref(wrapped);gst_object_unref(glDisplay);
    glDeleteTextures(3,planes);
    current(compositor); glDeleteFramebuffers(1,&pageFBO);glDeleteFramebuffers(1,&oracleFBO);
    glDeleteTextures(1,&pageTex);glDeleteTextures(1,&oracleTex);glDeleteProgram(p);
    current(consumer);glDeleteFramebuffers(1,&consumerFBO);glDeleteTextures(1,&consumerTex);
    eglDestroyImageKHR(display,consumerImage);eglDestroyImageKHR(display,pageImage);
    eglMakeCurrent(display,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT);
    eglDestroyContext(display,consumer);eglDestroyContext(display,compositor);eglDestroyContext(display,producer);
    eglTerminate(display);close(fd);gbm_bo_destroy(bo);gbm_device_destroy(gbm);close(drm);
    std::puts("PASS real host GPU I420 sampling, distinct page DMA-BUF and independent import; intentional page-black negative isolated");
}
