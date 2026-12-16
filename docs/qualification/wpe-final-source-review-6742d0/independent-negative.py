import pathlib,subprocess,tempfile,re
p=pathlib.Path('/repo/patches/wpewebkit-2.54.2/0002-gstreamer-live-seekable-range.patch')
with tempfile.TemporaryDirectory() as td:
 r=pathlib.Path(td); src=r/'Source/WebCore/platform/graphics/gstreamer';src.mkdir(parents=True)
 for f in ('MediaPlayerPrivateGStreamer.cpp','MediaPlayerPrivateGStreamer.h'):
  (src/f).write_bytes((pathlib.Path('/stock')/f).read_bytes())
 subprocess.run(['patch','-p1','--batch','--fuzz=0','-i',str(p)],cwd=r,check=True)
 s=(src/'MediaPlayerPrivateGStreamer.cpp').read_text()
 def body(sig):
  a=s.index(sig); b=s.index('{',a); end=b+1; depth=1
  while depth:
   depth+=(s[end]=='{')-(s[end]=='}');end+=1
  return s[a:end]
 cancel=body('void MediaPlayerPrivateGStreamer::cancelLoad()')
 code='''#include <iostream>
#define GST_DEBUG_OBJECT(...) do {} while(0)
constexpr int GST_STATE_READY=2;
struct MediaPlayer { enum class NetworkState { Empty, Idle, Loading, Loaded }; };
struct MediaPlayerPrivateGStreamer {
 bool m_liveSeekableQueryAllowed=true, m_pipeline=true;
 int invalidations=0, transitions=0;
 MediaPlayer::NetworkState m_networkState=MediaPlayer::NetworkState::Loaded;
 void invalidateLiveSeekableRange(bool){++invalidations;}
 void changePipelineState(int){++transitions;}
 void cancelLoad();
};
'''+cancel+'''
int main(){
 MediaPlayerPrivateGStreamer loaded;
 loaded.cancelLoad();
 bool noop=loaded.m_liveSeekableQueryAllowed && loaded.invalidations==0 && loaded.transitions==0;
 MediaPlayerPrivateGStreamer loading; loading.m_networkState=MediaPlayer::NetworkState::Loading;
 loading.cancelLoad();
 bool active=!loading.m_liveSeekableQueryAllowed && loading.invalidations==1 && loading.transitions==1;
 std::cout << "loaded no-op preserved: " << noop << " allowed=" << loaded.m_liveSeekableQueryAllowed << " invalidations=" << loaded.invalidations << " transitions=" << loaded.transitions << "\\n";
 std::cout << "active cancellation invalidates: " << active << "\\n";
 return !(noop && active);
}
'''
 (r/'negative.cpp').write_text(code)
 subprocess.run(['c++','-std=c++20','-Wall','-Wextra','-Werror',str(r/'negative.cpp'),'-o',str(r/'negative')],check=True)
 result=subprocess.run([str(r/'negative')]); print('cancel lifecycle negative exit=',result.returncode,flush=True)
 assert result.returncode==1
 load=body('void MediaPlayerPrivateGStreamer::load(const String& urlString)')
 err=body('void MediaPlayerPrivateGStreamer::loadingFailed(')
 eligible=body('bool MediaPlayerPrivateGStreamer::liveSeekableQueryEligible()')
 assert 'm_isSeeking = false;' in load and 'm_isSeekPending = false;' in load and 'm_seekPromise' not in load
 assert 'm_seekPromise' not in err
 assert 'GST_STATE(m_pipeline.get())' in eligible
 print('generated source: load resets pending flags without settling promise; direct error does not settle; eligibility reads raw GST_STATE')
