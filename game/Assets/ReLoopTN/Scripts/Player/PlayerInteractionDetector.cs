using ReLoopTN.Contracts;
using UnityEngine;
using UnityEngine.InputSystem;

namespace ReLoopTN.Player
{
    /// <summary>
    /// Detects nearby IInteractable objects (waste, handover points, shade/water zones)
    /// and triggers interaction via PC [E] key or mobile UI button.
    /// </summary>
    public class PlayerInteractionDetector : MonoBehaviour
    {
        [SerializeField] private float detectRadius = 2.4f;
        [SerializeField] private LayerMask interactableMask = ~0;

        private readonly Collider[] _hits = new Collider[16];
        private IInteractable _focused;
        private CitizenPlayerController _playerController;

        public IInteractable FocusedInteractable => _focused;

        private void Awake()
        {
            _playerController = GetComponent<CitizenPlayerController>();
        }

        private void Update()
        {
            RefreshFocus();

            Keyboard kb = Keyboard.current;
            if (kb != null && kb.eKey.wasPressedThisFrame)
                TriggerInteract();
        }

        public void TriggerInteract()
        {
            if (_focused == null || !_focused.CanInteract)
                return;

            if (_playerController != null)
            {
                if (_focused.GetType().Name.Contains("Waste"))
                    _playerController.PlayPickUpAnimation();
                else
                    _playerController.PlayInteractAnimation();
            }

            _focused.Interact(gameObject);
            RefreshFocus();
        }

        private void RefreshFocus()
        {
            int count = Physics.OverlapSphereNonAlloc(transform.position + Vector3.up * 0.7f, detectRadius, _hits, interactableMask, QueryTriggerInteraction.Collide);
            IInteractable best = null;
            float bestDistSq = float.MaxValue;

            for (int i = 0; i < count; i++)
            {
                Collider col = _hits[i];
                if (col == null || col.transform.IsChildOf(transform))
                    continue;

                if (col.TryGetComponent<IInteractable>(out var candidate) && candidate.CanInteract)
                {
                    float d = (candidate.InteractionTransform.position - transform.position).sqrMagnitude;
                    if (d < bestDistSq)
                    {
                        bestDistSq = d;
                        best = candidate;
                    }
                }
            }

            if (!ReferenceEquals(best, _focused))
            {
                _focused = best;
                GameEvents.RaiseInteractableFocused(_focused);
            }
        }
    }
}
