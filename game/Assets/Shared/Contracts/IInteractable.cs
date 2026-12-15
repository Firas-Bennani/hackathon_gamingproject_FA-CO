using UnityEngine;

namespace ReLoopTN.Shared
{
    /// <summary>
    /// Contract implemented by any interactive world object (waste, worker, micro-point, water/rest point).
    /// </summary>
    public interface IInteractable
    {
        string InteractionPrompt { get; }
        bool CanInteract(GameObject interactor);
        void Interact(GameObject interactor);
    }
}
