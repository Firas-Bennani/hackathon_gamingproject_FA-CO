// ReMedina — human-like motion for any character: drives the Animator "Speed" (AC_CitizenPlayer), or swings limbs
// procedurally (Leg_L/Leg_R/Arm_L/Arm_R, stride locked to distance so feet do not slide), or drives Amal's
// ProceduralCharacterMotion (static GLB meshes: bob, weight shift, breathing). Speed is measured from the transform.
using UnityEngine;
using UnityEngine.SceneManagement;
using ReLoopTN.Dev2;
using ReLoopTN.Player;

namespace ReMedina
{
    [DisallowMultipleComponent]
    public class HumanMotion : MonoBehaviour
    {
        [Tooltip("Speed (m/s) that counts as a normal walk (Speed param 0.5 = walk, 1 = run).")]
        public float walkSpeed = 1.6f;
        public float runSpeed = 6.4f;
        [Tooltip("Metres per full stride cycle (two steps).")]
        public float strideLength = 1.3f;
        public float legSwing = 32f, armSwing = 26f;
        public float breatheAmount = 0.018f;

        public float CurrentSpeed { get; private set; }

        private Animator _anim;
        private bool _animHasSpeed;
        private bool _drivenByPlayer;     // CitizenPlayerController already sets Speed
        private ProceduralCharacterMotion _pcm;
        private Transform _legL, _legR, _armL, _armR, _torso;
        private Quaternion _legL0, _legR0, _armL0, _armR0;
        private Vector3 _torsoScale0;
        private Vector3 _lastPos;
        private float _lastYaw, _phase, _blend;

        private static readonly int SpeedHash = Animator.StringToHash("Speed");

        private void Start()
        {
            _anim = GetComponentInChildren<Animator>();
            if (_anim != null && _anim.runtimeAnimatorController != null)
                foreach (var p in _anim.parameters) if (p.nameHash == SpeedHash && p.type == AnimatorControllerParameterType.Float) _animHasSpeed = true;
            _drivenByPlayer = GetComponent<CitizenPlayerController>() != null;
            if (!_animHasSpeed)
            {
                _legL = Find("Leg_L"); _legR = Find("Leg_R"); _armL = Find("Arm_L"); _armR = Find("Arm_R"); _torso = Find("Torso");
                if (_legL) _legL0 = _legL.localRotation; if (_legR) _legR0 = _legR.localRotation;
                if (_armL) _armL0 = _armL.localRotation; if (_armR) _armR0 = _armR.localRotation;
                if (_torso) _torsoScale0 = _torso.localScale;
                if (_legL == null && _armL == null)
                {
                    _pcm = GetComponent<ProceduralCharacterMotion>();
                    if (_pcm == null) _pcm = gameObject.AddComponent<ProceduralCharacterMotion>();
                }
            }
            _lastPos = transform.position; _lastYaw = transform.eulerAngles.y;
        }

        private Transform Find(string n)
        {
            foreach (var t in GetComponentsInChildren<Transform>(true)) if (t.name == n) return t;
            return null;
        }

        private void LateUpdate()
        {
            float dt = Mathf.Max(Time.deltaTime, 1e-4f);
            Vector3 d = transform.position - _lastPos; d.y = 0;
            float dist = d.magnitude;
            _lastPos = transform.position;
            CurrentSpeed = Mathf.Lerp(CurrentSpeed, dist / dt, 1f - Mathf.Exp(-10f * dt));
            float yaw = transform.eulerAngles.y;
            float turn = Mathf.DeltaAngle(_lastYaw, yaw) / dt; _lastYaw = yaw;
            bool moving = CurrentSpeed > 0.15f;

            if (_animHasSpeed)
            {
                if (!_drivenByPlayer)
                {
                    float n = CurrentSpeed <= walkSpeed ? 0.5f * CurrentSpeed / walkSpeed
                                                        : 0.5f + 0.5f * Mathf.InverseLerp(walkSpeed, runSpeed, CurrentSpeed);
                    _anim.SetFloat(SpeedHash, Mathf.Clamp01(n), 0.1f, dt);
                }
                return;
            }

            if (_pcm != null)
            {
                _pcm.SetState(moving ? MotionState.Walk : MotionState.Idle);
                _pcm.SetTurnRate(turn / 180f);
                return;
            }

            // procedural limbs, phase advanced by distance -> no foot sliding
            _blend = Mathf.MoveTowards(_blend, moving ? 1f : 0f, dt * 4f);
            _phase += dist / Mathf.Max(0.2f, strideLength) * Mathf.PI * 2f;
            float s = Mathf.Sin(_phase) * _blend;
            if (_legL) _legL.localRotation = _legL0 * Quaternion.Euler(s * legSwing, 0, 0);
            if (_legR) _legR.localRotation = _legR0 * Quaternion.Euler(-s * legSwing, 0, 0);
            if (_armL) _armL.localRotation = _armL0 * Quaternion.Euler(-s * armSwing, 0, 0);
            if (_armR) _armR.localRotation = _armR0 * Quaternion.Euler(s * armSwing, 0, 0);
            if (_torso)
            {
                float br = 1f + Mathf.Sin(Time.time * 2.1f) * breatheAmount * (1f - _blend);
                _torso.localScale = new Vector3(_torsoScale0.x * (2f - br), _torsoScale0.y * br, _torsoScale0.z * br);
            }
        }

        // ---------- automatic: every scene, every character gets HumanMotion ----------
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        private static void Hook()
        {
            SceneManager.sceneLoaded -= OnLoaded;
            SceneManager.sceneLoaded += OnLoaded;
            AttachAll();
        }

        private static void OnLoaded(Scene s, LoadSceneMode m) => AttachAll();

        /// <summary>Adds HumanMotion to every ProceduralCharacterMotion character and every Animator using a "Speed" float.</summary>
        public static void AttachAll()
        {
            foreach (var p in Object.FindObjectsByType<ProceduralCharacterMotion>(FindObjectsInactive.Exclude))
                if (p.GetComponent<HumanMotion>() == null) p.gameObject.AddComponent<HumanMotion>();
            foreach (var a in Object.FindObjectsByType<Animator>(FindObjectsInactive.Exclude))
            {
                if (a.runtimeAnimatorController == null || a.GetComponentInParent<HumanMotion>() != null) continue;
                bool has = false;
                foreach (var p in a.parameters) if (p.nameHash == SpeedHash && p.type == AnimatorControllerParameterType.Float) has = true;
                if (has) a.gameObject.AddComponent<HumanMotion>();
            }
        }
    }
}
