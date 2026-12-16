using System.Collections.Generic;
using ReLoopTN.Contracts;
using UnityEngine;

namespace ReLoopTN.World
{
    /// <summary>
    /// Spawns and tracks the 5 waste categories throughout the medina street,
    /// holds the citizen's collected bag, and triggers mock/YOLO scanning on pickup.
    /// </summary>
    public class WasteSpawnSystem : MonoBehaviour
    {
        [SerializeField] private List<WastePickupItem> spawnItems = new List<WastePickupItem>();

        private readonly List<WasteType> _carriedWaste = new List<WasteType>();
        private IWasteScannerService _scannerService;

        public IReadOnlyList<WasteType> CarriedWaste => _carriedWaste;
        public int CarriedCount => _carriedWaste.Count;

        private void Awake()
        {
            _scannerService = new MockWasteScannerService();
            BindExistingItems();
        }

        public void RegisterItems(IEnumerable<WastePickupItem> items)
        {
            spawnItems.Clear();
            spawnItems.AddRange(items);
            BindExistingItems();
        }

        private void BindExistingItems()
        {
            for (int i = 0; i < spawnItems.Count; i++)
            {
                WastePickupItem item = spawnItems[i];
                if (item != null)
                    item.Initialize(item.WasteType, HandleItemPickedUp, item.transform.Find("HoloRing") != null);
            }
        }

        private void HandleItemPickedUp(WastePickupItem item)
        {
            _carriedWaste.Add(item.WasteType);
            GameEvents.RaiseWasteCollected(item.WasteType, item.transform.position);

            _scannerService.RequestScan(item.WasteType, result =>
            {
                GameEvents.RaiseWasteScanned(result);
                // Mock sort completion hook for Dev 1 standalone testing; Dev 2's sorting mini-game replaces/handles this on integration.
                GameEvents.RaiseSortCompleted(result.WasteType, true);
            });
        }

        public bool TryConsumeOneWaste(out WasteType type)
        {
            if (_carriedWaste.Count > 0)
            {
                type = _carriedWaste[0];
                _carriedWaste.RemoveAt(0);
                return true;
            }

            type = WasteType.PET;
            return false;
        }

        public void RespawnAllWaste()
        {
            for (int i = 0; i < spawnItems.Count; i++)
            {
                if (spawnItems[i] != null)
                    spawnItems[i].SetCollected(false);
            }
        }
    }
}
