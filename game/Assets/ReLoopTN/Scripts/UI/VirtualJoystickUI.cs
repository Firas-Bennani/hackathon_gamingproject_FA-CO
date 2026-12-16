using ReLoopTN.Player;
using UnityEngine;
using UnityEngine.EventSystems;

namespace ReLoopTN.UI
{
    /// <summary>
    /// On-screen virtual joystick and touch-drag camera look pad for Android
    /// (also usable with mouse in Editor for testing mobile controls).
    /// </summary>
    public class VirtualJoystickUI : MonoBehaviour, IPointerDownHandler, IDragHandler, IPointerUpHandler
    {
        [SerializeField] private RectTransform background;
        [SerializeField] private RectTransform handle;
        [SerializeField] private float maxRadius = 56f;
        [SerializeField] private bool isLookPad;

        private CitizenPlayerController _player;
        private ThirdPersonCameraController _camera;
        private Vector2 _lastPointerPos;

        public void Configure(RectTransform bg, RectTransform knob, bool lookMode)
        {
            background = bg;
            handle = knob;
            isLookPad = lookMode;
        }

        private void ResolveTargets()
        {
            if (_player == null) _player = FindAnyObjectByType<CitizenPlayerController>();
            if (_camera == null) _camera = FindAnyObjectByType<ThirdPersonCameraController>();
        }

        public void OnPointerDown(PointerEventData eventData)
        {
            ResolveTargets();
            _lastPointerPos = eventData.position;
            if (!isLookPad)
                OnDrag(eventData);
        }

        public void OnDrag(PointerEventData eventData)
        {
            ResolveTargets();
            if (isLookPad)
            {
                Vector2 delta = eventData.position - _lastPointerPos;
                _lastPointerPos = eventData.position;
                _camera?.AddMobileLookDelta(delta);
                return;
            }

            if (background == null || handle == null)
                return;

            if (RectTransformUtility.ScreenPointToLocalPointInRectangle(background, eventData.position, eventData.pressEventCamera, out Vector2 localPos))
            {
                Vector2 clamped = Vector2.ClampMagnitude(localPos, maxRadius);
                handle.anchoredPosition = clamped;
                _player?.SetMobileMoveInput(clamped / maxRadius);
            }
        }

        public void OnPointerUp(PointerEventData eventData)
        {
            if (isLookPad)
                return;

            if (handle != null)
                handle.anchoredPosition = Vector2.zero;
            _player?.SetMobileMoveInput(Vector2.zero);
        }
    }
}
