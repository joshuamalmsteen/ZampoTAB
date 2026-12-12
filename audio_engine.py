import os
import glob

class SoundEngine:
    def __init__(self):
        self.fs = None
        self.sfid = None
        self.backend_name = "Sin audio"
        self._init_fluidsynth()

    def _find_soundfont(self):
        # 1. Priorizar SoundFont embebido en la carpeta del programa (para distribución)
        local_dir = os.path.dirname(os.path.abspath(__file__))
        local_sf2 = glob.glob(os.path.join(local_dir, "*.sf2"))
        if local_sf2:
            return next(iter(local_sf2))

        # 2. Buscar bancos instalados en Linux (Ubuntu / Manjaro)
        candidates = [
            "/usr/share/sounds/sf2/FluidR3_GM.sf2",
            "/usr/share/sounds/sf2/Roland SC-55 v3.7.sf2",
            "/usr/share/sounds/sf2/TimGM6mb.sf2",
            "/usr/share/soundfonts/FluidR3_GM.sf2",
            "/usr/share/soundfonts/default.sf2",
        ]
        for path in candidates:
            if os.path.exists(path):
                return path
        return None

    def _init_fluidsynth(self):
        sf_path = self._find_soundfont()
        if not sf_path:
            return
        try:
            import fluidsynth
            self.fs = fluidsynth.Synth()
            # En Ubuntu/Linux PipeWire/PulseAudio o ALSA funcionan directo
            for driver in ["pulseaudio", "pipewire", "alsa", None]:
                try:
                    if driver:
                        self.fs.start(driver=driver)
                    else:
                        self.fs.start()
                    break
                except Exception:
                    continue

            self.sfid = self.fs.sfload(sf_path)
            # Asignar instrumento 75 (Pan Flute / Zampoña) en los primeros 8 canales MIDI
            for ch in [c for c in range(16) if c != 9]:
                self.fs.program_select(ch, self.sfid, 0, 75)
            # Asignar banco 128 (Percusion GM) al canal 9 para el metronomo
            self.fs.program_select(9, self.sfid, 128, 0)
            self.backend_name = f"FluidSynth ({os.path.basename(sf_path)})"
        except Exception as e:
            print("Aviso de audio:", e)
            self.fs = None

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
