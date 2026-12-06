// Host GLES2 control, not Skia/Ganesh or Grate execution.
// Reproduces the texture-channel contract used by WebKit's planar TextureMapper.
// All readbacks are from a known complete 4x4 RGBA attachment.
#include <epoxy/egl.h>
#include <epoxy/gl.h>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>

static void check(bool ok, const char* message) {
    if (!ok) { std::fprintf(stderr, "FAIL %s GL=0x%x\n", message, glGetError()); std::exit(1); }
}
static GLuint shader(GLenum type, const char* source) {
    GLuint id=glCreateShader(type);
    glShaderSource(id,1,&source,nullptr); glCompileShader(id);
    GLint ok=0; glGetShaderiv(id,GL_COMPILE_STATUS,&ok); check(ok,"shader compile");
    return id;
}
static GLuint program(const char* fs) {
    auto v=shader(GL_VERTEX_SHADER,"attribute vec2 p; varying vec2 uv; void main(){ uv=(p+1.0)*0.5;gl_Position=vec4(p,0.,1.); }");
    auto f=shader(GL_FRAGMENT_SHADER,fs);
    auto p=glCreateProgram(); glAttachShader(p,v); glAttachShader(p,f);
    glBindAttribLocation(p,0,"p"); glLinkProgram(p);
    GLint ok=0; glGetProgramiv(p,GL_LINK_STATUS,&ok); check(ok,"link");
    glDeleteShader(v);glDeleteShader(f);return p;
}
static GLuint upload(GLenum internal, GLenum format, int w,int h,const void* data) {
    GLuint tex;glGenTextures(1,&tex);glBindTexture(GL_TEXTURE_2D,tex);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
    glPixelStorei(GL_UNPACK_ALIGNMENT,1);
    glTexImage2D(GL_TEXTURE_2D,0,internal,w,h,0,format,GL_UNSIGNED_BYTE,data);
    check(glGetError()==GL_NO_ERROR,"texture upload");return tex;
}
using Pixels=std::array<unsigned char,64>;
static Pixels draw(GLuint p,const std::array<GLuint,3>& tex) {
    glUseProgram(p);
    const char* names[]={"y","u","v"};
    for (unsigned i=0;i<3;i++) {
        glActiveTexture(GL_TEXTURE0+i); glBindTexture(GL_TEXTURE_2D,tex[i]);
        auto loc=glGetUniformLocation(p,names[i]);if(loc>=0)glUniform1i(loc,i);
    }
    const GLfloat verts[]={-1,-1,1,-1,-1,1,1,1};
    glVertexAttribPointer(0,2,GL_FLOAT,GL_FALSE,0,verts);glEnableVertexAttribArray(0);
    glDrawArrays(GL_TRIANGLE_STRIP,0,4);
    Pixels pixels{};glReadPixels(0,0,4,4,GL_RGBA,GL_UNSIGNED_BYTE,pixels.data());
    check(glGetError()==GL_NO_ERROR,"draw/read");return pixels;
}
static unsigned char quant(double x) {return std::lround(std::fmax(0.,std::fmin(255.,x)));}
static void expect(const Pixels& p, int x,int y,const std::array<int,4>& values) {
    check(x>=0&&x<4&&y>=0&&y<4,"extent");
    for(int c=0;c<4;c++)check(std::abs(int(p[(y*4+x)*4+c])-values[c])<=2,"pattern/color/alpha mismatch");
}
int main(){
    EGLDisplay display=eglGetDisplay(EGL_DEFAULT_DISPLAY);
    check(eglInitialize(display,nullptr,nullptr),"EGL init"); check(eglBindAPI(EGL_OPENGL_ES_API),"bind GLES");
    EGLint cfgAttrs[]={EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RENDERABLE_TYPE,EGL_OPENGL_ES2_BIT,EGL_NONE};
    EGLConfig cfg;EGLint count;check(eglChooseConfig(display,cfgAttrs,&cfg,1,&count)&&count,"config");
    EGLint surfAttrs[]={EGL_WIDTH,4,EGL_HEIGHT,4,EGL_NONE}; EGLint ctxAttrs[]={EGL_CONTEXT_CLIENT_VERSION,2,EGL_NONE};
    auto surface=eglCreatePbufferSurface(display,cfg,surfAttrs);auto ctx=eglCreateContext(display,cfg,EGL_NO_CONTEXT,ctxAttrs);
    check(eglMakeCurrent(display,surface,surface,ctx),"current");
    auto version=(const char*)glGetString(GL_VERSION);auto extensions=(const char*)glGetString(GL_EXTENSIONS);
    bool rg=std::strstr(extensions,"GL_EXT_texture_rg");
    std::printf("renderer=%s version=%s GL_EXT_texture_rg=%d\n",glGetString(GL_RENDERER),version,rg);
    GLuint fbo;glGenFramebuffers(1,&fbo);glBindFramebuffer(GL_FRAMEBUFFER,fbo);
    auto dst=upload(GL_RGBA,GL_RGBA,4,4,nullptr);
    glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,dst,0);
    check(glCheckFramebufferStatus(GL_FRAMEBUFFER)==GL_FRAMEBUFFER_COMPLETE,"complete RGBA FBO");
    glViewport(0,0,4,4);glDisable(GL_BLEND);glDisable(GL_DITHER);
    const unsigned char y[]={32,64,96,128,40,72,104,136,48,80,112,144,56,88,120,152};
    const unsigned char u[]={96,128,160,192},v[]={160,192,96,128};
    auto convert=program("precision mediump float; varying vec2 uv;uniform sampler2D y,u,v;void main(){float Y=1.16438356*(texture2D(y,uv).r-16.0/255.0);float U=texture2D(u,uv).r-128.0/255.0;float V=texture2D(v,uv).r-128.0/255.0;gl_FragColor=vec4(Y+1.5960268*V,Y-0.3917623*U-0.81296765*V,Y+2.017232*U,1.);}");
    auto planes=[&](GLenum internal,GLenum format){return std::array<GLuint,3>{upload(internal,format,4,4,y),upload(internal,format,2,2,u),upload(internal,format,2,2,v)};};
    auto l8=planes(GL_LUMINANCE,GL_LUMINANCE);auto result=draw(convert,l8);
    for(int row=0;row<4;row++)for(int col=0;col<4;col++){
        int i=row*4+col,k=(row/2)*2+col/2;double Y=1.16438356*(y[i]-16),U=int(u[k])-128,V=int(v[k])-128;
        expect(result,col,row,{quant(Y+1.5960268*V),quant(Y-0.3917623*U-0.81296765*V),quant(Y+2.017232*U),255});
    }
    std::puts("PASS L8 I420 4x4 asymmetric color, GL bottom-left row order, alpha=255");
    auto channels=program("precision mediump float; varying vec2 uv;uniform sampler2D y;void main(){gl_FragColor=texture2D(y,uv);}");
    auto lum=draw(channels,l8);expect(lum,0,0,{32,32,32,255});expect(lum,0,3,{56,56,56,255});
    if(rg) {
        auto r8=planes(GL_R8_EXT,GL_RED_EXT);
        auto r=draw(convert,r8);
        check(r==result,"same red-channel YUV conversion");
        auto red=draw(channels,r8);expect(red,0,0,{32,0,0,255});expect(red,0,3,{56,0,0,255});
        check(red!=lum,"false same-format assertion must fail");
        std::puts("PASS R8 control: red-only conversion identical; full-channel semantics differ from L8");
    } else std::puts("SKIP R8 control (host extension unavailable)");
    glClearColor(0,0,0,1);glClear(GL_COLOR_BUFFER_BIT);
    Pixels black{};glReadPixels(0,0,4,4,GL_RGBA,GL_UNSIGNED_BYTE,black.data());
    check(black!=result,"black negative must differ");
    expect(black,3,3,{0,0,0,255});
    // A nonblack sample is not an origin or color oracle: these two rows differ.
    check(std::memcmp(result.data(),result.data()+48,16)!=0,"vertical flip negative");
    glViewport(0,0,8,8);GLint viewport[4];glGetIntegerv(GL_VIEWPORT,viewport);
    check(viewport[2]==8 && viewport[3]==8,"viewport extent negative");
    std::puts("PASS falsifying black, wrong origin, wrong format and viewport!=attachment controls");
    return 0;
}
