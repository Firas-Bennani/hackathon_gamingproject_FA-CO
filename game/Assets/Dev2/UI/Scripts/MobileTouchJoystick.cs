using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// Mobile-ready on-screen virtual joystick (works with finger touch and mouse drag).
    /// </summary>
    public class MobileTouchJoystick : MonoBehaviour, IPointerDownHandler, IDragHandler, IPointerUpHandler
    {
        private RectTransform _bg;
        private RectTransform _handle;
        private float _radius = 52f;
        private Vector2 _direction;

        public Vector2 Direction => _direction;

        public void Initialize(RectTransform bg, RectTransform handle, float radius = 52f)
        {
            _bg = bg;
            _handle = handle;
            _radius = radius;
        }

        public void OnPointerDown(PointerEventData eventData) => OnDrag(eventData);

        public void OnDrag(PointerEventData eventData)
        {
            if (_bg == null || _handle == null) return;
            if (!RectTransformUtility.ScreenPointToLocalPointInRectangle(_bg, eventData.position, eventData.pressEventCamera, out Vector2 localPos))
                return;

            Vector2 clamped = Vector2.ClampMagnitude(localPos, _radius);
            _handle.anchoredPosition = clamped;
            _direction = clamped / _radius;
        }

        public void OnPointerUp(PointerEventData eventData)
        {
            _direction = Vector2.zero;
            if (_handle != null) _handle.anchoredPosition = Vector2.zero;
        }
    }
}
