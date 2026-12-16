using UnityEngine;

namespace ReLoopTN.Integration
{
    /// <summary>
    /// Adapts any Dev 2 ReLoopTN.Shared.IInteractable (BarbechaWorkerAI, RecyclingCenterPoint, WastePickupItem)
    /// so Dev 1's PlayerInteractionDetector and [E / Tap] HUD prompt work seamlessly with it.
    /// </summary>
    public class SharedInteractableBridge : MonoBehaviour, ReLoopTN.Contracts.IInteractable
    {
        private ReLoopTN.Shared.IInteractable _sharedTarget;

        private void Awake()
        {
            ResolveTarget();
        }

        private void ResolveTarget()
        {
            if (_sharedTarget != null)
                return;

            foreach (var mb in GetComponents<MonoBehaviour>())
            {
                if (mb is ReLoopTN.Shared.IInteractable shared)
                {
                    _sharedTarget = shared;
                    break;
                }
            }
        }

        public string PromptText
        {
            get
            {
                ResolveTarget();
                return _sharedTarget != null ? _sharedTarget.InteractionPrompt : name;
            }
        }

        public bool CanInteract
        {
            get
            {
                ResolveTarget();
                return _sharedTarget != null && _sharedTarget.CanInteract(gameObject);
            }
        }

        public Transform InteractionTransform => transform;

        public void Interact(GameObject interactor)
        {
            ResolveTarget();
            if (_sharedTarget == null || !_sharedTarget.CanInteract(interactor))
                return;

            _sharedTarget.Interact(interactor);
            Dev2WorldBridge.Instance?.NotifySharedInteraction(gameObject, _sharedTarget);
        }
    }
}
