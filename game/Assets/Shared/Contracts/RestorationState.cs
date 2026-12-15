using System;

namespace ReLoopTN.Shared
{
    /// <summary>
    /// Neighbourhood environmental restoration phases from polluted to restored.
    /// </summary>
    public enum RestorationState
    {
        Polluted = 0,
        Recovering = 1,
        Clean = 2,
        Restored = 3
    }

    [Serializable]
    public struct RestorationSnapshot
    {
        public float Percentage;
        public RestorationState State;
        public bool IsHeatwaveActive;
    }
}
