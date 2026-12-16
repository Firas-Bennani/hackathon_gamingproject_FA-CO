// ReMedina — persistent background music (loops across scenes, crossfade-ready), global mute (PlayerPrefs), small UI SFX.
using System.Collections;
using UnityEngine;
using ReLoopTN.Dev2;

namespace ReMedina
{
    public class MusicPlayer : MonoBehaviour
    {
        public static MusicPlayer I { get; private set; }
        public const string DefaultTrack = "remedina_theme_3ab_el_lyeli"; // Assets/ReMedina/Audio/Music/Resources/
        public float MusicVolume = 0.35f;

        private AudioSource _a, _b, _sfx;
        private bool _aActive = true;

        public static bool Muted => RM.S != null && RM.S.Muted;

        private void Awake()
        {
            I = this;
            _a = NewSource(true); _b = NewSource(true);
            _sfx = NewSource(false); _sfx.volume = 0.6f;
            ApplyMute();
        }

        private void Start()
        {
            var clip = Resources.Load<AudioClip>(DefaultTrack);
            if (clip != null) Play(clip, 1.5f);
            else Debug.LogWarning("[ReMedina] music clip missing: " + DefaultTrack);
        }

        private AudioSource NewSource(bool loop)
        {
            var s = gameObject.AddComponent<AudioSource>();
            s.loop = loop; s.playOnAwake = false; s.spatialBlend = 0; s.volume = 0;
            return s;
        }

        /// <summary>Crossfade to a clip (no-op if already playing it).</summary>
        public void Play(AudioClip clip, float fade = 1.2f)
        {
            var cur = _aActive ? _a : _b;
            if (cur.clip == clip && cur.isPlaying) return;
            var next = _aActive ? _b : _a;
            _aActive = !_aActive;
            next.clip = clip; next.volume = 0; next.Play();
            StopAllCoroutines();
            StartCoroutine(Cross(cur, next, fade));
        }

        /// <summary>Temporarily lower the music (e.g. while Rafiq speaks or a video plays). 1 = normal.</summary>
        public void Duck(float factor) { _duck = Mathf.Clamp01(factor); }
        private float _duck = 1f;

        private void Update()
        {
            var cur = _aActive ? _a : _b;
            if (!_fading && cur.isPlaying) cur.volume = Mathf.MoveTowards(cur.volume, MusicVolume * _duck, Time.unscaledDeltaTime);
        }

        private bool _fading;
        private IEnumerator Cross(AudioSource from, AudioSource to, float fade)
        {
            _fading = true;
            float t = 0, v0 = from.volume;
            while (t < fade)
            {
                t += Time.unscaledDeltaTime;
                float k = t / fade;
                from.volume = Mathf.Lerp(v0, 0, k);
                to.volume = Mathf.Lerp(0, MusicVolume * _duck, k);
                yield return null;
            }
            from.Stop();
            _fading = false;
        }

        // ---------- mute ----------
        public static void SetMuted(bool muted)
        {
            RM.S.Muted = muted; RM.S.Save();
            ApplyMute();
        }

        public static void ApplyMute()
        {
            AudioListener.volume = Muted ? 0f : 1f;
            if (Dev2AudioManager.Instance != null) Dev2AudioManager.Instance.SetMuted(Muted);
        }

        // ---------- SFX (Dev2AudioManager when present in the scene, else a local tone) ----------
        public static void Click() { if (I != null) I.Tone(660, 880, 0.06f, 0.25f); }
        public static void Pickup() { if (Dev2AudioManager.Instance != null) Dev2AudioManager.Instance.PlayPickup(); else if (I != null) I.Tone(520, 780, 0.14f); }
        public static void Success() { if (I != null) I.Tone(587, 880, 0.18f); }
        public static void Fail() { if (I != null) I.Tone(220, 150, 0.18f); }
        public static void Upgrade() { if (Dev2AudioManager.Instance != null) Dev2AudioManager.Instance.PlayUpgrade(); else if (I != null) I.Tone(440, 880, 0.28f); }
        public static void Hit() { if (Dev2AudioManager.Instance != null) Dev2AudioManager.Instance.PlayHit(); else if (I != null) I.Tone(180, 95, 0.10f); }

        public void Tone(float startHz, float endHz, float duration, float gain = 0.35f)
        {
            if (Muted) return;
            const int rate = 22050;
            int n = Mathf.Max(256, Mathf.RoundToInt(rate * duration));
            var clip = AudioClip.Create("sfx", n, 1, rate, false);
            var data = new float[n];
            float phase = 0;
            for (int i = 0; i < n; i++)
            {
                float t = (float)i / n;
                phase += 2f * Mathf.PI * Mathf.Lerp(startHz, endHz, t) / rate;
                data[i] = Mathf.Sin(phase) * (1f - t) * Mathf.Min(1f, t * 12f) * gain;
            }
            clip.SetData(data, 0);
            _sfx.PlayOneShot(clip);
        }
    }
}
