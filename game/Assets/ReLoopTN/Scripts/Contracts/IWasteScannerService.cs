using System;

namespace ReLoopTN.Contracts
{
    [Serializable]
    public struct WasteScanResult
    {
        public WasteType WasteType;
        public float Confidence;
        public string SortingTip;
        public bool IsMock;
    }

    /// <summary>
    /// Contract for waste recognition (mocked locally during game dev, replaced by YOLO ONNX in orchestration).
    /// </summary>
    public interface IWasteScannerService
    {
        void RequestScan(WasteType expectedOrMockType, Action<WasteScanResult> onComplete);
    }
}
