using UnityEngine;

namespace ReLoopTN.Contracts
{
    /// <summary>
    /// Shared interaction contract implemented by waste pickups, handover points,
    /// micro-points, water points, and worker NPCs.
    /// </summary>
    public interface IInteractable
    {
        string PromptText { get; }
        Transform InteractionTransform { get; }
        bool CanInteract { get; }
        void Interact(GameObject interactor);
    }
}
