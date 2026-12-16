using UnityEngine;
using Unity.Scripting.LifecycleManagement;
using ReLoopTN.Shared;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// Dev 2 Audio Manager with procedural SFX synthesis (zero missing asset errors)
    /// plus optional Inspector AudioClips for Rafiq Darija voice lines and ambience.
    /// </summary>
    [AutoStaticsCleanup]
    public partial class Dev2AudioManager : MonoBehaviour
    {
        [Header("Optional Custom Clips (Ambience / Rafiq Darija)")]
        [SerializeField] private AudioClip pollutedAmbienceClip;
        [SerializeField] private AudioClip restoredAmbienceClip;
        [SerializeField] private AudioClip[] rafiqDarijaClips;

        private AudioSource _sfxSource;
        private AudioSource _ambienceSource;
        private bool _muted;

        public static Dev2AudioManager Instance { get; private set; }
        public bool IsMuted => _muted;

        private void Awake()
        {
            Instance = this;
            _sfxSource = gameObject.AddComponent<AudioSource>();
            _sfxSource.playOnAwake = false;
            _sfxSource.volume = 0.55f;

            _ambienceSource = gameObject.AddComponent<AudioSource>();
            _ambienceSource.loop = true;
            _ambienceSource.volume = 0.18f;
            if (pollutedAmbienceClip != null)
            {
                _ambienceSource.clip = pollutedAmbienceClip;
                _ambienceSource.Play();
            }
        }

        private void OnEnable()
        {
            GameEvents.OnWasteScanned += HandleScanned;
            GameEvents.OnWasteSorted += HandleSorted;
            GameEvents.OnPollueurDefeated += HandleDefeated;
            GameEvents.OnCitizenLevelUp += HandleLevelUp;
            GameEvents.OnRestorationUpdated += HandleRestoration;
        }

        private void OnDisable()
        {
            GameEvents.OnWasteScanned -= HandleScanned;
            GameEvents.OnWasteSorted -= HandleSorted;
            GameEvents.OnPollueurDefeated -= HandleDefeated;
            GameEvents.OnCitizenLevelUp -= HandleLevelUp;
            GameEvents.OnRestorationUpdated -= HandleRestoration;
        }

        public void SetMuted(bool muted)
        {
            _muted = muted;
            _sfxSource.mute = muted;
            _ambienceSource.mute = muted;
        }

        public void PlayPickup() => PlayTone(520f, 780f, 0.14f);
        public void PlayRallyHorn() => PlayTone(330f, 495f, 0.25f);
        public void PlayHit() => PlayTone(180f, 95f, 0.10f);
        public void PlayUpgrade() => PlayTone(440f, 880f, 0.28f);

        public void PlayRafiqClip()
        {
            if (_muted) return;
            if (rafiqDarijaClips != null && rafiqDarijaClips.Length > 0)
            {
                var clip = rafiqDarijaClips[Random.Range(0, rafiqDarijaClips.Length)];
                if (clip != null) { _sfxSource.PlayOneShot(clip); return; }
            }
            PlayTone(392f, 523f, 0.18f);
        }

        private void HandleScanned(WasteScanResult _) => PlayPickup();
        private void HandleSorted(WasteType _, bool ok, int __) => PlayTone(ok ? 587f : 220f, ok ? 880f : 150f, 0.18f);
        private void HandleDefeated(string _) => PlayTone(260f, 110f, 0.35f);
        private void HandleLevelUp(string _) => PlayUpgrade();

        private void HandleRestoration(RestorationSnapshot snap)
        {
            if (snap.State == RestorationState.Restored && restoredAmbienceClip != null && _ambienceSource.clip != restoredAmbienceClip)
            {
                _ambienceSource.clip = restoredAmbienceClip;
                _ambienceSource.Play();
            }
        }

        private void PlayTone(float startHz, float endHz, float duration)
        {
            if (_muted || _sfxSource == null) return;
            const int sampleRate = 22050;
            int samples = Mathf.Max(256, Mathf.RoundToInt(sampleRate * duration));
            var clip = AudioClip.Create("SFX_Tone", samples, 1, sampleRate, false);
            float[] data = new float[samples];
            float phase = 0f;
            for (int i = 0; i < samples; i++)
            {
                float t = (float)i / samples;
                float freq = Mathf.Lerp(startHz, endHz, t);
                phase += (2f * Mathf.PI * freq) / sampleRate;
                float env = (1f - t) * Mathf.Min(1f, t * 12f);
                data[i] = Mathf.Sin(phase) * env * 0.35f;
            }
            clip.SetData(data, 0);
            _sfxSource.PlayOneShot(clip);
        }
    }
}
