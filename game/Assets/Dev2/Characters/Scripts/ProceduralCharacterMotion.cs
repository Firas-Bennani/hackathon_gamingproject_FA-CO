using UnityEngine;

namespace ReLoopTN.Dev2
{
    public enum MotionState
    {
        Idle,
        Walk,
        Attack,
        Defeated
    }

    /// <summary>
    /// Realistic procedural motion for static GLB meshes:
    /// natural stride weight-shift, shoulder/torso yaw counter-twist, turn banking,
    /// organic idle look-around, pickup crouch dip, and grounded contact shadow disc.
    /// </summary>
    public class ProceduralCharacterMotion : MonoBehaviour
    {
        [SerializeField] private Transform visualRoot;
        [SerializeField] private float walkBobHeight = 0.055f;
        [SerializeField] private float walkBobSpeed = 10.5f;
        [SerializeField] private float walkHipSwayAngle = 4.5f;
        [SerializeField] private float walkTorsoTwistYaw = 5.5f;
        [SerializeField] private float forwardMoveLean = 6.5f;
        [SerializeField] private float idleBreatheAmount = 0.022f;
        [SerializeField] private bool addContactShadow = true;

        private MotionState _state = MotionState.Idle;
        private Vector3 _baseLocalPos;
        private Vector3 _baseLocalScale;
        private Quaternion _baseLocalRot;
        private float _attackTimer;
        private float _pickupTimer;
        private float _phaseOffset;
        private float _moveBlend;
        private float _turnBank;
        private bool _initialized;

        private void Awake()
        {
            CacheBaseTransform();
            if (addContactShadow) EnsureContactShadow();
        }

        public void SetVisualRoot(Transform target)
        {
            visualRoot = target;
            _initialized = false;
            CacheBaseTransform();
        }

        private void CacheBaseTransform()
        {
            if (_initialized) return;
            if (visualRoot == null) visualRoot = transform;
            _baseLocalPos = visualRoot.localPosition;
            _baseLocalScale = visualRoot.localScale;
            _baseLocalRot = visualRoot.localRotation;
            _phaseOffset = Random.Range(0f, Mathf.PI * 2f);
            _initialized = true;
        }

        private void EnsureContactShadow()
        {
            if (transform.Find("ContactShadow") != null) return;
            var shadow = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            shadow.name = "ContactShadow";
            Destroy(shadow.GetComponent<Collider>());
            shadow.transform.SetParent(transform, false);
            shadow.transform.localPosition = new Vector3(0f, 0.008f, 0f);
            shadow.transform.localScale = new Vector3(0.85f, 0.005f, 0.85f);
            var rend = shadow.GetComponent<Renderer>();
            Shader s = Shader.Find("Universal Render Pipeline/Unlit") ?? Shader.Find("Unlit/Color");
            var mat = new Material(s);
            Color c = new Color(0.05f, 0.04f, 0.03f, 0.25f);
            mat.color = c;
            if (mat.HasProperty("_BaseColor")) mat.SetColor("_BaseColor", c);
            if (mat.HasProperty("_Surface")) mat.SetFloat("_Surface", 1f);
            mat.SetInt("_SrcBlend", (int)UnityEngine.Rendering.BlendMode.SrcAlpha);
            mat.SetInt("_DstBlend", (int)UnityEngine.Rendering.BlendMode.OneMinusSrcAlpha);
            mat.SetInt("_ZWrite", 0);
            mat.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
            mat.renderQueue = 3000;
            rend.sharedMaterial = mat;
        }

        public void SetState(MotionState state)
        {
            CacheBaseTransform();
            _state = state;
        }

        public void SetTurnRate(float signedTurnAmount)
        {
            _turnBank = Mathf.Clamp(signedTurnAmount, -1f, 1f) * 9f;
        }

        public void TriggerAttackPulse()
        {
            CacheBaseTransform();
            _attackTimer = 0.28f;
        }

        public void TriggerPickupDip()
        {
            CacheBaseTransform();
            _pickupTimer = 0.26f;
        }

        private void Update()
        {
            if (!_initialized || visualRoot == null) return;

            if (_state == MotionState.Defeated)
            {
                visualRoot.localScale = Vector3.Lerp(visualRoot.localScale, Vector3.zero, Time.deltaTime * 6f);
                return;
            }

            float targetMove = _state == MotionState.Walk ? 1f : 0f;
            _moveBlend = Mathf.Lerp(_moveBlend, targetMove, Time.deltaTime * 9f);

            float t = Time.time + _phaseOffset;
            float stride = t * walkBobSpeed;
            Vector3 offset = Vector3.zero;
            Vector3 scaleMult = Vector3.one;

            // Natural human stride: double-frequency vertical bob + single-frequency lateral shift & shoulder twist
            float walkBounce = Mathf.Abs(Mathf.Sin(stride)) * walkBobHeight * _moveBlend;
            float lateralWeightShift = Mathf.Sin(stride) * 0.035f * _moveBlend;
            float rollSway = Mathf.Sin(stride) * walkHipSwayAngle * _moveBlend;
            float yawTwist = Mathf.Cos(stride) * walkTorsoTwistYaw * _moveBlend;
            float pitchLean = forwardMoveLean * _moveBlend;

            // Organic idle weight-shift + gentle look-around + chest breathing
            float idleWeight = Mathf.Sin(t * 1.15f) * 1.4f * (1f - _moveBlend);
            float idleLookYaw = Mathf.Sin(t * 0.7f) * 4.0f * (1f - _moveBlend);
            float breathe = 1f + Mathf.Sin(t * 2.2f) * idleBreatheAmount * (1f - _moveBlend * 0.4f);

            scaleMult.y = breathe;
            offset.y += walkBounce;
            offset.x += lateralWeightShift;

            if (_attackTimer > 0f)
            {
                _attackTimer -= Time.deltaTime;
                float p = Mathf.Sin((_attackTimer / 0.28f) * Mathf.PI);
                offset.z += p * 0.30f;
                offset.y += p * 0.09f;
                pitchLean += p * 15f;
                yawTwist += p * 14f;
            }

            if (_pickupTimer > 0f)
            {
                _pickupTimer -= Time.deltaTime;
                float p = Mathf.Sin((_pickupTimer / 0.26f) * Mathf.PI);
                offset.y -= p * 0.14f;
                pitchLean += p * 22f;
            }

            Quaternion dynamicTilt = Quaternion.Euler(pitchLean, yawTwist + idleLookYaw, rollSway + idleWeight - _turnBank * _moveBlend);
            _turnBank = Mathf.Lerp(_turnBank, 0f, Time.deltaTime * 8f);

            visualRoot.localPosition = Vector3.Lerp(visualRoot.localPosition, _baseLocalPos + offset, Time.deltaTime * 16f);
            visualRoot.localRotation = Quaternion.Slerp(visualRoot.localRotation, dynamicTilt * _baseLocalRot, Time.deltaTime * 15f);
            visualRoot.localScale = Vector3.Scale(_baseLocalScale, scaleMult);
        }
    }
}
