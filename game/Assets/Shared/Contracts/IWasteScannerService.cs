using System;

namespace ReLoopTN.Shared
{
    [Serializable]
    public struct WasteScanResult
    {
        public WasteType Category;
        public float Confidence;
        public string Label;
        public bool IsMockResult;
    }

    /// <summary>
    /// Contract for waste recognition (local mock during Unity dev, YOLO ONNX at final integration).
    /// </summary>
    public interface IWasteScannerService
    {
        void Scan(Action<WasteScanResult> onCompleted, WasteType? forcedMockCategory = null);
    }
}
