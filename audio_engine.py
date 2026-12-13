import os
import sys
import glob
import ctypes
import ctypes.util

class SoundEngine:
    def __init__(self):
        self.fs = None
        self.sfid = None
        self.backend_name = "Sin audio"
        self._init_fluidsynth()

    def _candidate_dirs(self):
        dirs = []
        if getattr(sys, "_MEIPASS", None):
            dirs.append(sys._MEIPASS)
        if getattr(sys, "frozen", False):
            exe_dir = os.path.dirname(os.path.abspath(sys.executable))
            dirs.append(exe_dir)
            if sys.platform == "darwin":
                contents_dir = os.path.dirname(exe_dir)
                dirs.append(os.path.join(contents_dir, "Frameworks"))
                dirs.append(os.path.join(contents_dir, "Resources"))
        here = os.path.dirname(os.path.abspath(__file__))
        dirs.append(here)
        return list(dict.fromkeys(dirs))

    def _find_soundfont(self):
        for base in self._candidate_dirs():
            for d in [os.path.join(base, "assets"), base]:
                sf2_files = glob.glob(os.path.join(d, "*.sf2"))
                if sf2_files:
                    return sorted(sf2_files)[0]

        candidates = [
            "/usr/share/sounds/sf2/FluidR3_GM.sf2",
            "/usr/share/sounds/sf2/Roland SC-55 v3.7.sf2",
            "/usr/share/sounds/sf2/TimGM6mb.sf2",
            "/usr/share/soundfonts/FluidR3_GM.sf2",
            "/usr/share/soundfonts/default.sf2",
            "/opt/homebrew/share/soundfonts/default.sf2",
            "/usr/local/share/soundfonts/default.sf2",
        ]
        for path in candidates:
            if os.path.exists(path):
                return path
        return None

    def _patch_find_library(self):
        if sys.platform == "win32":
            patterns = ["libfluidsynth*.dll", "fluidsynth*.dll"]
        elif sys.platform == "darwin":
            patterns = ["libfluidsynth*.dylib"]
        else:
            patterns = ["libfluidsynth*.so*"]

        found_lib = None
        for d in self._candidate_dirs():
            if sys.platform == "win32" and hasattr(os, "add_dll_directory") and os.path.isdir(d):
                try:
                    os.add_dll_directory(d)
                except Exception:
                    pass
            if os.path.isdir(d):
                os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")
            for pat in patterns:
                matches = glob.glob(os.path.join(d, pat))
                if matches:
                    found_lib = sorted(matches)[0]
                    break
            if found_lib:
                break

        if found_lib:
            orig_find = ctypes.util.find_library
            def _custom_find(name):
                if "fluidsynth" in name.lower():
                    return found_lib
                return orig_find(name)
            ctypes.util.find_library = _custom_find
            ctypes.CDLL(found_lib)
        return found_lib

    def _init_fluidsynth(self):
        sf_path = self._find_soundfont()
        if not sf_path:
            self.backend_name = "Sin audio (falta .sf2)"
            return
        try:
            self._patch_find_library()
            import fluidsynth

            if sys.platform == "win32":
                drivers = ["wasapi", "dsound", "sdl3", "winmm", None]
            elif sys.platform == "darwin":
                drivers = ["coreaudio", "sdl3", "portaudio", None]
            else:
                drivers = ["pulseaudio", "pipewire", "alsa", None]

            started_fs = None
            last_err = ""
            for driver in drivers:
                try:
                    fs_try = fluidsynth.Synth()
                    if driver:
                        fs_try.start(driver=driver)
                    else:
                        fs_try.start()
                    started_fs = fs_try
                    break
                except Exception as drv_e:
                    last_err = str(drv_e)
                    try:
                        fs_try.delete()
                    except Exception:
                        pass

            if not started_fs:
                self.fs = None
                self.backend_name = f"Sin audio (driver: {last_err[:35]})"
                return

            self.fs = started_fs
            self.sfid = self.fs.sfload(sf_path)
            for ch in [c for c in range(16) if c != 9]:
                self.fs.program_select(ch, self.sfid, 0, 75)
            # Asignar banco 128 (Percusion GM) al canal 9 para el metronomo
            self.fs.program_select(9, self.sfid, 128, 0)
            self.backend_name = f"FluidSynth ({os.path.basename(sf_path)})"
        except Exception as e:
            self.fs = None
            self.backend_name = f"Sin audio ({str(e)[:40]})"

    def play_metronome_click(self, is_downbeat=False):
        if self.fs:
            # Canal 9 (percusión GM): 76 = Hi Wood Block (tiempo 1), 77 = Low Wood Block
            note = 76 if is_downbeat else 77
            vel = 115 if is_downbeat else 80
            self.fs.noteon(9, note, vel)

    def load_soundfont(self, sf_path):
        if not self.fs or not sf_path or not os.path.exists(sf_path):
            return False
        try:
            self.stop_all()
            if self.sfid is not None:
                self.fs.sfunload(self.sfid)
            self.sfid = self.fs.sfload(sf_path)
            for ch in [c for c in range(16) if c != 9]:
                self.fs.program_select(ch, self.sfid, 0, 75)
            self.fs.program_select(9, self.sfid, 128, 0)
            self.backend_name = f"FluidSynth ({os.path.basename(sf_path)})"
            return True
        except Exception as e:
            print("Error cargando SoundFont:", e)
            return False

    def set_channel_mix(self, channel, volume=100, pan=64):
        if self.fs:
            self.fs.cc(channel, 7, max(0, min(127, int(volume))))
            self.fs.cc(channel, 10, max(0, min(127, int(pan))))

    def note_on(self, channel, midi_note, velocity=100):
        if self.fs and midi_note is not None:
            self.fs.noteon(channel, int(midi_note), velocity)

    def note_off(self, channel, midi_note):
        if self.fs and midi_note is not None:
            self.fs.noteoff(channel, int(midi_note))

    def stop_all(self):
        if self.fs:
            for ch in range(16):
                self.fs.cc(ch, 123, 0)  # All Notes Off
                self.fs.cc(ch, 120, 0)  # All Sound Off
                for note in range(24, 108):
                    self.fs.noteoff(ch, note)

    def close(self):
        if self.fs:
            self.fs.delete()
