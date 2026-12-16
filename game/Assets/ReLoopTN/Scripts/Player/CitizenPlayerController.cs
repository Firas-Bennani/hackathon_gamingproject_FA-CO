using UnityEngine;
using UnityEngine.InputSystem;

namespace ReLoopTN.Player
{
    [RequireComponent(typeof(CharacterController))]
    public class CitizenPlayerController : MonoBehaviour
    {
        private static readonly int SpeedHash = Animator.StringToHash("Speed");
        private static readonly int PickUpHash = Animator.StringToHash("PickUp");
        private static readonly int SortHash = Animator.StringToHash("Sort");
        private static readonly int InteractHash = Animator.StringToHash("Interact");

        [Header("Movement")]
        [SerializeField] private float walkSpeed = 3.8f;
        [SerializeField] private float runSpeed = 6.4f;
        [SerializeField] private float rotationSpeed = 12f;
        [SerializeField] private float gravity = -18f;

        private CharacterController _controller;
        private Animator _animator;
        private Transform _cameraTransform;
        private Vector2 _mobileMoveInput;
        private bool _mobileSprintHeld;
        private float _verticalVelocity;
        private bool _controlsEnabled = true;

        public void SetCameraTransform(Transform camTransform) => _cameraTransform = camTransform;
        public void SetMobileMoveInput(Vector2 move) => _mobileMoveInput = Vector2.ClampMagnitude(move, 1f);
        public void SetMobileSprint(bool sprinting) => _mobileSprintHeld = sprinting;
        public void SetControlsEnabled(bool enabled) => _controlsEnabled = enabled;

        private void Awake()
        {
            _controller = GetComponent<CharacterController>();
            _animator = GetComponent<Animator>();
            if (_cameraTransform == null && Camera.main != null)
                _cameraTransform = Camera.main.transform;
        }

        private void Update()
        {
            if (!_controlsEnabled)
            {
                UpdateAnimator(0f);
                return;
            }

            Vector2 moveInput = ReadCombinedMoveInput();
            bool isSprinting = ReadSprintInput();

            Vector3 camForward = _cameraTransform != null ? _cameraTransform.forward : Vector3.forward;
            Vector3 camRight = _cameraTransform != null ? _cameraTransform.right : Vector3.right;
            camForward.y = 0f;
            camRight.y = 0f;
            camForward.Normalize();
            camRight.Normalize();

            Vector3 desiredDir = camForward * moveInput.y + camRight * moveInput.x;
            float inputMag = Mathf.Clamp01(desiredDir.magnitude);
            float targetSpeed = isSprinting ? runSpeed : walkSpeed;

            if (inputMag > 0.05f)
            {
                Vector3 horizontalMove = desiredDir.normalized * (targetSpeed * inputMag);
                Quaternion targetRot = Quaternion.LookRotation(desiredDir.normalized, Vector3.up);
                transform.rotation = Quaternion.Slerp(transform.rotation, targetRot, rotationSpeed * Time.deltaTime);

                if (_controller.isGrounded && _verticalVelocity < 0f)
                    _verticalVelocity = -2f;
                _verticalVelocity += gravity * Time.deltaTime;

                horizontalMove.y = _verticalVelocity;
                _controller.Move(horizontalMove * Time.deltaTime);
            }
            else
            {
                if (_controller.isGrounded && _verticalVelocity < 0f)
                    _verticalVelocity = -2f;
                _verticalVelocity += gravity * Time.deltaTime;
                _controller.Move(new Vector3(0f, _verticalVelocity, 0f) * Time.deltaTime);
            }

            float animSpeed = inputMag > 0.05f ? (isSprinting ? 1f : 0.45f * inputMag) : 0f;
            UpdateAnimator(animSpeed);

            if (transform.position.y < -3f)
            {
                _controller.enabled = false;
                transform.position = new Vector3(transform.position.x, 0.25f, transform.position.z);
                _verticalVelocity = 0f;
                _controller.enabled = true;
            }
        }

        private Vector2 ReadCombinedMoveInput()
        {
            Vector2 kbMove = Vector2.zero;
            Keyboard kb = Keyboard.current;
            if (kb != null)
            {
                if (kb.wKey.isPressed || kb.upArrowKey.isPressed) kbMove.y += 1f;
                if (kb.sKey.isPressed || kb.downArrowKey.isPressed) kbMove.y -= 1f;
                if (kb.dKey.isPressed || kb.rightArrowKey.isPressed) kbMove.x += 1f;
                if (kb.aKey.isPressed || kb.leftArrowKey.isPressed) kbMove.x -= 1f;
            }

            Vector2 combined = kbMove.sqrMagnitude > 0.01f ? kbMove : _mobileMoveInput;
            return Vector2.ClampMagnitude(combined, 1f);
        }

        private bool ReadSprintInput()
        {
            Keyboard kb = Keyboard.current;
            bool kbShift = kb != null && (kb.leftShiftKey.isPressed || kb.rightShiftKey.isPressed);
            return kbShift || _mobileSprintHeld;
        }

        private void UpdateAnimator(float normalizedSpeed)
        {
            if (_animator != null)
                _animator.SetFloat(SpeedHash, normalizedSpeed, 0.08f, Time.deltaTime);
        }

        public void PlayPickUpAnimation()
        {
            if (_animator != null) _animator.SetTrigger(PickUpHash);
        }

        public void PlaySortAnimation()
        {
            if (_animator != null) _animator.SetTrigger(SortHash);
        }

        public void PlayInteractAnimation()
        {
            if (_animator != null) _animator.SetTrigger(InteractHash);
        }
    }
}
