using UnityEngine;
using ReLoopTN.Shared;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// Collectible waste pile or garbage bag in the street.
    /// </summary>
    public class WastePickupItem : MonoBehaviour, IInteractable
    {
        [SerializeField] private WasteType wasteType = WasteType.PET;
        [SerializeField] private float weightKg = 1.5f;
        [SerializeField] private float baseValueTnd = 2.0f;
        [SerializeField] private float respawnSeconds = 12f;

        private bool _isCollected;
        private float _respawnTimer;

        public WasteType Category => wasteType;
        public float WeightKg => weightKg;
        public float BaseValueTnd => baseValueTnd;
        public bool IsAvailable => !_isCollected && gameObject.activeInHierarchy;

        public string InteractionPrompt => $"Ramasser {wasteType} ({weightKg:F1} kg)";

        public void Configure(WasteType type, float kg, float valueTnd)
        {
            wasteType = type;
            weightKg = kg;
            baseValueTnd = valueTnd;
        }

        public bool CanInteract(GameObject interactor) => IsAvailable;

        public void Interact(GameObject interactor)
        {
            Collect();
        }

        public bool Collect()
        {
            if (_isCollected) return false;
            _isCollected = true;
            _respawnTimer = respawnSeconds;
            SetVisualsVisible(false);
            GameplayVfxSpawner.SpawnBurst(transform.position, new Color(0.25f, 0.88f, 0.45f), 10, 2.5f, 0.11f);

            GameEvents.RaiseWasteScanned(new WasteScanResult
            {
                Category = wasteType,
                Confidence = 0.95f,
                Label = wasteType.ToString(),
                IsMockResult = true
            });
            return true;
        }

        private void Update()
        {
            if (!_isCollected) return;
            _respawnTimer -= Time.deltaTime;
            if (_respawnTimer <= 0f)
            {
                _isCollected = false;
                SetVisualsVisible(true);
            }
        }

        private void SetVisualsVisible(bool visible)
        {
            foreach (var r in GetComponentsInChildren<Renderer>(true))
                r.enabled = visible;
            foreach (var c in GetComponentsInChildren<Collider>(true))
                c.enabled = visible;
        }
    }
}
