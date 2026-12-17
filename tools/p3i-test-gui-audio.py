#!/usr/bin/env python3
"""Run the patched engine's menu policy and PCM negotiation on the CI host."""
from pathlib import Path
import runpy
import struct
import subprocess
import sys
import tempfile

root = Path(sys.argv[1]) / "xbmc/cores/AudioEngine"
ae = (root / "Engines/ActiveAE/ActiveAE.cpp").read_text()
alsa = (root / "Sinks/AESinkALSA.cpp").read_text()
sink = (root / "Engines/ActiveAE/ActiveAESink.cpp").read_text()


def between(source, start, end):
    begin = source.index(start)
    return source[begin:source.index(end, begin)]


# Exercise actual production predicates (including identical-format reopen)
# and the ALSA hw_params sequence using libasound's in-process null device.
predicate = between(ae, "bool CActiveAE::GuiLatencyEnabled()", "bool CActiveAE::InitSink(")
recovery = between(ae, "        m_guiUnavailable = true;", "        continue;")
notify = between(ae, "        case CActiveAEControlProtocol::GUI_LATENCY:", "          [[fallthrough]];")
notify = notify[notify.index("          if ("):].replace("return;", "return false;")
configure = between(ae, "  const bool guiOnly = UseGuiSink(", "    FlushEngine();")
geometry = between(alsa, "  snd_pcm_uframes_t periodSize, bufferSize;", "  /* set the format parameters */")
minimum = between((root / "Sinks/AESinkALSA.h").read_text(), "#define AE_MIN_PERIODSIZE", "\n")
cpp = r"""
#include <alsa/asoundlib.h>
#include <algorithm>
#include <cassert>
#include <chrono>
#include <string>
#include <vector>
using namespace std;
enum {AE_SOUND_OFF, AE_FMT_FLOAT, AE_FMT_RAW, LOGDEBUG, LOGINFO, LOGWARNING};
struct CLog { template<class... T> static void Log(T...) {} };
namespace AE { struct AESinkDevice { string name,driver; }; }
struct Layout { unsigned n=2; unsigned Count() const {return n;} };
struct AEAudioFormat { int m_dataFormat=AE_FMT_FLOAT; Layout m_channelLayout; unsigned m_sampleRate=44100; };
struct CSettings { enum { SETTING_AUDIOOUTPUT_LOWLATENCY }; };
struct CServiceBroker {
  static inline bool live=true;
  static CServiceBroker* GetSettingsComponent() {static CServiceBroker broker; return &broker;}
  CServiceBroker* GetSettings() {return this;}
  bool GetBool(int id){ assert(id==CSettings::SETTING_AUDIOOUTPUT_LOWLATENCY); return live; }
};
using namespace std::chrono_literals;
enum {AE_TOP_CONFIGURED_PLAY, AE_TOP_CONFIGURED_IDLE, AE_TOP_RECONFIGURING,
      AE_TOP_CONFIGURED_SUSPEND, AE_TOP_ERROR};
struct CActiveAE {
  bool m_guiUnavailable=false, m_guiSink=false;
  vector<int> m_streams;
  struct { bool lowLatencyMode=true; int guisoundmode=1; string driver="ALSA", device="surround71:CARD=AMLAUGESOUND,DEV=0"; } m_settings;
  bool GuiLatencyEnabled() const;
  bool m_extDeferData=false,m_extError=false;
  int m_state=AE_TOP_CONFIGURED_PLAY,configures=0;
  vector<int> m_sounds_playing{1};
  chrono::milliseconds m_extTimeout{};
  void Configure(){assert(m_guiUnavailable && m_streams.empty());++configures;}
  void fallback(){
""" + recovery + r"""
  }
  bool UseGuiSink(const AEAudioFormat&,const AE::AESinkDevice&) const;
  bool CompareFormat(AEAudioFormat,AEAudioFormat){return true;}
  bool refresh(AEAudioFormat m_sinkRequestFormat, bool m_extDrain=false, bool m_extDeferData=false) {
    struct CAESinkFactory {
      static AE::AESinkDevice ParseDevice(string name) {return {name,"ALSA"};}
    };
""" + notify + r"""
    return true;
  }
  bool needsOpen(AEAudioFormat m_sinkRequestFormat,AE::AESinkDevice dev){
    string m_currDevice=dev.name;
    auto m_sinkFormat=m_sinkRequestFormat,oldSinkRequestFormat=m_sinkRequestFormat;
""" + configure + r"""
      return true;
    }
    return false;
  }
};
""" + predicate + "\n" + minimum + r"""
bool negotiate(snd_pcm_t* m_pcm, unsigned sampleRate, bool m_guiOnly,
               bool m_passthrough=false, unsigned channelCount=2) {
  struct {unsigned sampleRate;} inconfig{sampleRate};
  snd_pcm_hw_params_t *hw_params,*hw_params_copy;
  snd_pcm_hw_params_alloca(&hw_params);
  snd_pcm_hw_params_alloca(&hw_params_copy);
  assert(snd_pcm_hw_params_any(m_pcm, hw_params)>=0);
  assert(!snd_pcm_hw_params_set_access(m_pcm,hw_params,SND_PCM_ACCESS_RW_INTERLEAVED));
  assert(!snd_pcm_hw_params_set_format(m_pcm,hw_params,SND_PCM_FORMAT_S24_LE));
  assert(!snd_pcm_hw_params_set_rate(m_pcm,hw_params,sampleRate,0));
  assert(!snd_pcm_hw_params_set_channels(m_pcm,hw_params,channelCount));
""" + geometry + r"""
  assert(periodSize==sampleRate/(m_guiOnly?100:20));
  assert(bufferSize==4*periodSize);
  return true;
}
int main() {
  CActiveAE e;
  AEAudioFormat f;
  AE::AESinkDevice d{"surround71:CARD=AMLAUGESOUND,DEV=0","ALSA"};
  for(unsigned rate:{44100u,48000u}){
    f.m_sampleRate=rate;
    assert(e.needsOpen(f,d) && e.refresh(f));
    assert(!e.refresh(f,true) && !e.refresh(f,false,true));
    e.m_guiSink=true;
    assert(!e.refresh(f));
    CServiceBroker::live=false;
    assert(e.refresh(f));
    CServiceBroker::live=true;
    assert(!e.needsOpen(f,d));
    e.m_streams={1};
    assert(!e.refresh(f));
    CServiceBroker::live=false;
    assert(!e.refresh(f));
    CServiceBroker::live=true;
    assert(e.needsOpen(f,d));
    e.m_guiSink=false;
    assert(!e.needsOpen(f,d)); // paused stream still exists
    e.m_streams.push_back(2);
    assert(!e.needsOpen(f,d));
    e.m_streams.clear();
    assert(e.needsOpen(f,d));
    // The media policy stays cached during playback, the menu reads the live setting.
    for(bool enable:{false,true}){
      e.m_streams={1};
      e.m_settings.lowLatencyMode=!enable;
      CServiceBroker::live=enable;
      assert(!e.refresh(f) && !e.needsOpen(f,d));
      e.m_streams.clear();
      assert(e.needsOpen(f,d)==enable && e.refresh(f)==enable);
    }
    e.m_guiUnavailable=true;
    assert(!e.needsOpen(f,d));
    e.m_guiUnavailable=false;
    snd_pcm_t* pcm=nullptr;
    assert(!snd_pcm_open(&pcm,"null",SND_PCM_STREAM_PLAYBACK,0));
    assert(!negotiate(pcm,rate,true,true));
    assert(!negotiate(pcm,rate,true,false,6));
    assert(negotiate(pcm,rate,true));
    assert(!snd_pcm_hw_free(pcm));
    assert(negotiate(pcm,rate,false));
    snd_pcm_close(pcm);
  }
  for(int state:{AE_TOP_CONFIGURED_PLAY,AE_TOP_CONFIGURED_IDLE,AE_TOP_RECONFIGURING,AE_TOP_CONFIGURED_SUSPEND}){
    for(bool playing:{false,true}){
      CActiveAE ae;
      ae.m_guiSink=true;
      ae.m_state=state;
      if(playing) ae.m_streams={1};
      ae.fallback();
      const bool reopen=!playing && state!=AE_TOP_CONFIGURED_SUSPEND;
      assert(ae.m_guiUnavailable && ae.configures==reopen && ae.m_sounds_playing.empty()==reopen);
    }
  }
  CActiveAE stale;
  stale.fallback();
  assert(stale.configures==0 && !stale.m_sounds_playing.empty());
  CActiveAE failed;
  failed.m_guiSink=true;
  failed.m_extError=true;
  failed.m_extDeferData=true;
  failed.m_state=AE_TOP_RECONFIGURING;
  failed.fallback();
  assert(!failed.m_extDeferData && failed.m_state==AE_TOP_ERROR && failed.m_extTimeout==500ms);
  assert(!e.UseGuiSink(f,{"hdmi:CARD=AMLAUGESOUND,DEV=0","ALSA"}));
  assert(!e.UseGuiSink(f,{d.name,"PULSE"}));
  f.m_dataFormat=AE_FMT_RAW; assert(!e.UseGuiSink(f,d));
  f.m_dataFormat=AE_FMT_FLOAT;
  f.m_channelLayout.n=8; assert(!e.UseGuiSink(f,d));
  f.m_channelLayout.n=2;
  f.m_sampleRate=192000; assert(!e.UseGuiSink(f,d));
  f.m_sampleRate=44100;
  CServiceBroker::live=false; assert(!e.UseGuiSink(f,d));
  CServiceBroker::live=true;
  e.m_settings.guisoundmode=0; assert(!e.UseGuiSink(f,d));
}
"""
# Inject write/start failures without modifying an audio device. Compile the
# actual sink methods and replace just their ALSA and actor dependencies.
writer = between(alsa, "unsigned int CAESinkALSA::AddPackets(", "\n}") + "\n}"
prime = between(sink, "void CActiveAESink::PrimeSink(", "void CActiveAESink::ReturnBuffers(")
cpp += r"""
#include <chrono>
#include <climits>
#include <memory>
using namespace std::chrono_literals;
constexpr int LOGERROR=3;
struct CAESinkALSA {
  bool m_pcm=true,m_fragmented=false,m_guiOnly=true;
  unsigned m_originalPeriodSize=441,m_guiUnderruns=0;
  struct {unsigned m_frameSize=8;} m_format;
  int fault=-EPIPE;
  int snd_pcm_writei(bool,void*,unsigned amount){return fault ? fault : int(amount);}
  int snd_pcm_recover(bool,int,int){return 0;}
  void HandleError(const char*,int){assert(false);}
  int snd_pcm_state(bool){return SND_PCM_STATE_PREPARED;}
  int snd_pcm_start(bool){return -EIO;}
  unsigned AddPackets(uint8_t**,unsigned,unsigned);
};
""" + writer + r"""
enum { S_TOP_UNCONFIGURED, S_TOP_CONFIGURED_PLAY };
struct CSinkDataProtocol {
  enum { RETURNSAMPLE, GUIFALLBACK };
  int notices=0;
  void SendInMessage(int signal){assert(signal==GUIFALLBACK);++notices;}
};
struct CSampleBuffer {};
struct Message {
  CSampleBuffer buf;
  CSampleBuffer* ptr=&buf;
  void* data=&ptr;
  int replies=0;
  void Reply(int code,CSampleBuffer** out,size_t size){
    assert(code==CSinkDataProtocol::RETURNSAMPLE && *out==ptr && size==sizeof(ptr));
    ++replies;
  }
};
struct CActiveAESink {
  bool m_guiOnly=true,m_extError=false,m_bStateMachineSelfTrigger=false;
  int m_state=-1, writes=0, failAt=0;
  unique_ptr<int> m_sink=make_unique<int>(1);
  chrono::milliseconds m_extTimeout{};
  CSampleBuffer m_sampleOfSilence;
  CSinkDataProtocol m_dataPort;
  void OutputSamples(CSampleBuffer*){ m_extError=(++writes==failAt); }
  void FailGuiSink(Message* pending=nullptr);
  void PrimeSink(Message*);
};
""" + prime + r"""
void faults(){
  uint8_t bytes[8]={};
  uint8_t* frame=bytes;
  CAESinkALSA playback;
  assert(playback.AddPackets(&frame,1,0)==0);
  assert(playback.AddPackets(&frame,1,0)==0);
  assert(playback.AddPackets(&frame,1,0)==INT_MAX);
  playback.fault=0;
  assert(playback.AddPackets(&frame,1,0)==INT_MAX);
  playback.m_guiOnly=false;
  assert(playback.AddPackets(&frame,1,0)==1);
  for(int fail=0;fail<=4;++fail){
    CActiveAESink s;
    Message msg;
    s.failAt=fail;
    s.PrimeSink(&msg);
    assert(s.writes==(fail?fail:4));
    assert(msg.replies==bool(fail) && s.m_dataPort.notices==bool(fail));
    assert(s.m_bStateMachineSelfTrigger==!fail && bool(s.m_sink)==!fail);
    assert(s.m_state==(fail?S_TOP_UNCONFIGURED:S_TOP_CONFIGURED_PLAY));
  }
  CActiveAESink keepalive;
  keepalive.PrimeSink(nullptr);
  assert(keepalive.writes==4 && !keepalive.m_bStateMachineSelfTrigger);
  CActiveAESink unplug;
  unplug.failAt=1;
  unplug.PrimeSink(nullptr);
  assert(unplug.writes==1 && unplug.m_dataPort.notices==1 && !unplug.m_sink);
  CActiveAESink media;
  Message msg;
  media.m_guiOnly=false;
  media.PrimeSink(&msg);
  assert(media.writes==1 && !msg.replies && media.m_bStateMachineSelfTrigger);
}
"""
cpp = cpp.replace("int main() {", "void faults();\nint main() {\n  faults();")

with tempfile.TemporaryDirectory() as tmp:
    test = Path(tmp) / "gui"
    subprocess.run(["g++", "-std=c++17", "-x", "c++", "-", "-lasound", "-o", test],
                   input=cpp, text=True, check=True)
    subprocess.run([test], check=True)

assert "UseGuiSink(newFormat, dev) != m_guiSink" in ae
assert "config.guiOnly = guiOnly;" in ae and "m_guiOnly = data->guiOnly;" in sink
assert "reply.guiOnly = m_guiOnly;" in sink and "m_guiSink = data->guiOnly;" in ae
assert "OpenSink(true);" in sink and "previous == m_sinkFormat" in sink
assert sink.count("PrimeSink(msg);") == 2
assert "PrimeSink(nullptr);" in between(sink, "    case S_TOP_CONFIGURED:", "case CSinkControlProtocol::VOLUME:")
failed = between(ae, "    if (!InitSink(guiOnly))", "    m_settings.driver = dev.driver;")
assert "m_currDevice.clear();" in failed and "m_guiUnavailable = true;" in failed
settings = (root / "Engines/ActiveAE/ActiveAESettings.cpp").read_text()
assert "settingSet.insert(CSettings::SETTING_AUDIOOUTPUT_LOWLATENCY);" in settings
assert "m_mode == MODE_RAW" in ae and "isTrueHDPassthrough" in ae
assert "CSinkDataProtocol::GUIFALLBACK" in ae and "CSinkDataProtocol::GUIFALLBACK" in sink
print("GUI policy, same-format transitions and ALSA null PCM passed")

# Keep the original audio out of CI. Check RIFF lengths, fade and preservation
# of a synthetic transient on the right channel and its stereo tail.
app = runpy.run_path(str(Path(__file__).with_name("p3i-apptv.py")))
fmt = struct.pack("<HHIIHH", 3, 2, 44100, 352800, 8, 32)
tone = struct.pack("<ff", 0.0, 0.25) * 100
pcm = struct.pack("<ff", 0.001, -0.001) * 4410 + tone
body = b"WAVEfmt " + struct.pack("<I", 16) + fmt + b"data" + struct.pack("<I", len(pcm)) + pcm
out, start, new = app["shorten"](b"RIFF" + struct.pack("<I", len(body)) + body)
assert start == 4410 and new == 176
assert len(out) == struct.unpack_from("<I", out, 4)[0] + 8
assert out[38:42] == b"fact" and struct.unpack_from("<I", out, 46)[0] == new + 100
assert struct.unpack_from("<ff", out, 58) == (0.0, 0.0) and out[58 + new*8:] == tone
print("Sound attack and RIFF validation passed")
