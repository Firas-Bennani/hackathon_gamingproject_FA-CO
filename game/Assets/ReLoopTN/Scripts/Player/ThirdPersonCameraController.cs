using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;

namespace ReLoopTN.Player
{
    /// <summary>
    /// Elevated 360-degree overhead follow and orbit camera for ReLoop TN.
    /// Supports mouse drag (left or right), scroll zoom, Q/E keyboard orbit, and Android touch look,
    /// without snagging on street props, signs, waste items, or overhead arches.
    /// </summary>
    public class ThirdPersonCameraController : MonoBehaviour
    {
        [SerializeField] private Transform target;
        [SerializeField] private Vector3 pivotOffset = new Vector3(0f, 1.85f, 0f);
        [SerializeField] private float distance = 3.6f;
        [SerializeField] private float minDistance = 1.8f;
        [SerializeField] private float maxDistance = 10.0f;
        [SerializeField] private float zoomSpeed = 0.6f;
        [SerializeField] private float mouseSensitivity = 0.28f;
        [SerializeField] private float keyOrbitSpeed = 110f;
        [SerializeField] private float touchSensitivity = 0.22f;
        [SerializeField] private float minPitch = 8f;
        [SerializeField] private float maxPitch = 62f;
        [SerializeField] private float followSmooth = 14f;
        [SerializeField] private LayerMask collisionMask = ~0;

        private float _yaw;
        private float _pitch = 22f;
        private Vector2 _mobileLookDelta;
        private bool _orbitEnabled = true;
        private float _currentBlockedDist;
        private readonly RaycastHit[] _hitBuffer = new RaycastHit[16];

        public void SetTarget(Transform newTarget)
        {
            target = newTarget;
            if (target != null)
                _yaw = target.eulerAngles.y;
            _currentBlockedDist = distance;
        }

        public void AddMobileLookDelta(Vector2 delta) => _mobileLookDelta += delta;
        public void SetOrbitEnabled(bool enabled) => _orbitEnabled = enabled;

        private void Awake()
        {
            _currentBlockedDist = distance;
        }

        private void LateUpdate()
        {
            if (target == null)
                return;

            if (_orbitEnabled)
            {
                Mouse mouse = Mouse.current;
                if (mouse != null)
                {
                    bool overUi = EventSystem.current != null && EventSystem.current.IsPointerOverGameObject();
                    if (mouse.rightButton.isPressed || (mouse.leftButton.isPressed && !overUi))
                    {
                        Vector2 delta = mouse.delta.ReadValue();
                        _yaw = Mathf.Repeat(_yaw + delta.x * mouseSensitivity, 360f);
                        _pitch = Mathf.Clamp(_pitch - delta.y * mouseSensitivity, minPitch, maxPitch);
                    }

                    float scroll = mouse.scroll.ReadValue().y;
                    if (Mathf.Abs(scroll) > 0.01f && !overUi)
                    {
                        distance = Mathf.Clamp(distance - Mathf.Sign(scroll) * zoomSpeed, minDistance, maxDistance);
                    }
                }

                Keyboard kb = Keyboard.current;
                if (kb != null)
                {
                    float keyYaw = 0f;
                    if (kb.qKey.isPressed) keyYaw -= 1f;
                    if (kb.eKey.isPressed && kb.qKey.isPressed == false)
                    {
                        // Leave E key free on single press for interaction; support Arrow/Bracket/C/Z or Q+Shift?
                        // Actually let Z / C or Q / R handle keyboard 360° orbit so [E] stays dedicated to Interact!
                    }
                    if (kb.zKey.isPressed) keyYaw -= 1f;
                    if (kb.cKey.isPressed) keyYaw += 1f;
                    if (Mathf.Abs(keyYaw) > 0.01f)
                        _yaw = Mathf.Repeat(_yaw + keyYaw * keyOrbitSpeed * Time.deltaTime, 360f);
                }

                if (_mobileLookDelta.sqrMagnitude > 0.0001f)
                {
                    _yaw = Mathf.Repeat(_yaw + _mobileLookDelta.x * touchSensitivity, 360f);
                    _pitch = Mathf.Clamp(_pitch - _mobileLookDelta.y * touchSensitivity, minPitch, maxPitch);
                    _mobileLookDelta = Vector2.zero;
                }
            }

            Quaternion orbitRot = Quaternion.Euler(_pitch, _yaw, 0f);
            Vector3 pivot = target.position + pivotOffset;
            Vector3 backDir = -(orbitRot * Vector3.forward);
            float resolvedDist = distance;

            // Only pull in for tall solid buildings (ignore small props, signs, arches, NPCs, waste, ground)
            int hitCount = Physics.SphereCastNonAlloc(pivot, 0.25f, backDir, _hitBuffer, distance, collisionMask, QueryTriggerInteraction.Ignore);
            for (int i = 0; i < hitCount; i++)
            {
                RaycastHit hit = _hitBuffer[i];
                if (hit.collider == null || hit.collider.transform.IsChildOf(target))
                    continue;
                if (IsSmallOrPassableObstacle(hit.collider))
                    continue;

                float candidate = Mathf.Max(minDistance * 0.65f, hit.distance - 0.35f);
                if (candidate < resolvedDist)
                    resolvedDist = candidate;
            }

            _currentBlockedDist = Mathf.Lerp(_currentBlockedDist <= 0.1f ? distance : _currentBlockedDist, resolvedDist, 1f - Mathf.Exp(-followSmooth * Time.deltaTime));
            Vector3 desiredPos = pivot + backDir * _currentBlockedDist;

            transform.position = Vector3.Lerp(transform.position, desiredPos, 1f - Mathf.Exp(-followSmooth * Time.deltaTime));
            transform.LookAt(pivot);
        }

        private static bool IsSmallOrPassableObstacle(Collider col)
        {
            Vector3 size = col.bounds.size;
            // Ground tiles (flat), street signs, lamps, waste items, dustbins, cars, benches
            if (size.y < 3.2f)
                return true;
            // Thin vertical poles or walls thinner than a building block
            if (size.x < 1.6f && size.z < 1.6f)
                return true;
            // Overhead bridges / Sabat arches high above street floor
            if (col.bounds.min.y > 2.2f)
                return true;
            if (col.GetComponent<CharacterController>() != null)
                return true;

            return false;
        }
    }
}
