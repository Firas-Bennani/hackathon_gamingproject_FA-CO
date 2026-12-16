using System;
using ReLoopTN.Contracts;
using UnityEngine;

namespace ReLoopTN.World
{
    /// <summary>
    /// Interactive waste pickup item in the medina street (PET, Aluminium, Glass, Cardboard, Organic).
    /// </summary>
    public class WastePickupItem : MonoBehaviour, IInteractable
    {
        [SerializeField] private WasteType wasteType = WasteType.PET;
        [SerializeField] private Transform visualRoot;
        [SerializeField] private bool animateMotion = true;
        [SerializeField] private float bobSpeed = 2.2f;
        [SerializeField] private float bobAmplitude = 0.08f;
        [SerializeField] private float spinSpeed = 48f;

        private Vector3 _visualBaseLocalPos;
        private bool _isCollected;
        private Action<WastePickupItem> _onPickedUp;

        public WasteType WasteType => wasteType;
        public string PromptText => $"Pick Up & Scan {wasteType.GetDisplayName()}";
        public Transform InteractionTransform => transform;
        public bool CanInteract => !_isCollected;

        private void Awake()
        {
            if (visualRoot == null && transform.childCount > 0)
                visualRoot = transform.GetChild(0);

            if (visualRoot != null)
                _visualBaseLocalPos = visualRoot.localPosition;
        }

        private void Update()
        {
            if (_isCollected || !animateMotion || visualRoot == null)
                return;

            float offset = Mathf.Sin(Time.time * bobSpeed) * bobAmplitude;
            visualRoot.localPosition = _visualBaseLocalPos + new Vector3(0f, offset, 0f);
            visualRoot.Rotate(0f, spinSpeed * Time.deltaTime, 0f, Space.Self);
        }

        public void Initialize(WasteType type, Action<WastePickupItem> onPickedUpCallback, bool enableMotion = true)
        {
            wasteType = type;
            _onPickedUp = onPickedUpCallback;
            animateMotion = enableMotion;
            SetCollected(false);
        }

        public void SetCollected(bool collected)
        {
            _isCollected = collected;
            gameObject.SetActive(!collected);
        }

        public void Interact(GameObject interactor)
        {
            if (_isCollected)
                return;

            SetCollected(true);
            _onPickedUp?.Invoke(this);
        }
    }
}
