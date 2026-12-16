using System;
using System.Collections.Generic;
using ReLoopTN.Shared;
using Unity.InferenceEngine;
using UnityEngine;

namespace ReLoopTN.AI
{
    public struct YoloDetection
    {
        public int ClassId;
        public string ClassName;
        public WasteType WasteCategory;
        public string LabelFr;
        public string PollueurName;
        public string BinName;
        public float Confidence;
        /// <summary>Normalized 0..1 box in top-left image space (xMin, yMin, width, height).</summary>
        public Rect NormalizedRect;
    }

    /// <summary>
    /// Runs the teammate's trained YOLO11s ONNX model (reloop_yolo11s.onnx) directly inside Unity
    /// via Unity Inference Engine (Sentis), supporting live webcam frames, 3D scene captures,
    /// and sample test images across the 5 ReLoop TN waste classes.
    /// </summary>
    public class YoloOnnxDetector : MonoBehaviour
    {
        public static readonly string[] YoloClasses = { "pet_plastic", "can", "glass", "cardboard", "organic" };

        private Model _runtimeModel;
        private Worker _worker;
        private RenderTexture _letterboxRt;
        private Material _blitMat;
        private bool _initialized;
        private string _initError;

        public bool IsModelReady => _initialized && _worker != null;
        public string BackendLabel => _worker != null ? _worker.backendType.ToString() : "Fallback";
        public string InitError => _initError;

        private void EnsureInitialized()
        {
            if (_initialized) return;
            _initialized = true;

            try
            {
                ModelAsset modelAsset = Resources.Load<ModelAsset>("AI/reloop_yolo11s");
                if (modelAsset == null)
                {
                    _initError = "Modèle Resources/AI/reloop_yolo11s.onnx introuvable.";
                    return;
                }

                _runtimeModel = ModelLoader.Load(modelAsset);
                try
                {
                    _worker = new Worker(_runtimeModel, BackendType.GPUCompute);
                }
                catch
                {
                    _worker = new Worker(_runtimeModel, BackendType.CPU);
                }

                _letterboxRt = new RenderTexture(640, 640, 0, RenderTextureFormat.ARGB32)
                {
                    filterMode = FilterMode.Bilinear
                };
            }
            catch (Exception ex)
            {
                _initError = ex.Message;
                Debug.LogWarning($"[YoloOnnxDetector] Init failed cleanly: {ex.Message}");
            }
        }

        public List<YoloDetection> Detect(Texture sourceTexture, float confThreshold = 0.30f, float iouThreshold = 0.45f)
        {
            var results = new List<YoloDetection>();
            if (sourceTexture == null) return results;

            EnsureInitialized();
            if (_worker == null || _letterboxRt == null) return results;

            int srcW = Mathf.Max(1, sourceTexture.width);
            int srcH = Mathf.Max(1, sourceTexture.height);

            float r = Mathf.Min(640f / srcW, 640f / srcH);
            float unpadW = srcW * r;
            float unpadH = srcH * r;
            float padX = (640f - unpadW) * 0.5f;
            float padY = (640f - unpadH) * 0.5f;

            // Letterbox source texture onto a 640x640 gray (114/255) canvas matching infer_demo.py
            RenderTexture prev = RenderTexture.active;
            RenderTexture.active = _letterboxRt;
            GL.Clear(true, true, new Color(114f / 255f, 114f / 255f, 114f / 255f, 1f));
            GL.PushMatrix();
            GL.LoadPixelMatrix(0f, 640f, 640f, 0f);
            Graphics.DrawTexture(new Rect(padX, padY, unpadW, unpadH), sourceTexture);
            GL.PopMatrix();
            RenderTexture.active = prev;

            using var inputTensor = new Tensor<float>(new TensorShape(1, 3, 640, 640));
            TextureConverter.ToTensor(_letterboxRt, inputTensor, new TextureTransform().SetTensorLayout(TensorLayout.NCHW).SetCoordOrigin(CoordOrigin.TopLeft));
            _worker.Schedule(inputTensor);

            if (!(_worker.PeekOutput(0) is Tensor<float> outputTensor))
                return results;

            float[] raw = outputTensor.DownloadToArray();
            // Shape [1, 9, 8400] -> 9 rows (cx, cy, w, h, c0..c4) across 8400 anchors
            int numAnchors = outputTensor.shape.rank >= 3 ? outputTensor.shape[2] : 8400;
            int numChannels = outputTensor.shape.rank >= 2 ? outputTensor.shape[1] : 9;
            int numClasses = Mathf.Min(5, numChannels - 4);
            if (numAnchors <= 0 || numClasses <= 0 || raw.Length < (4 + numClasses) * numAnchors)
                return results;

            var candidates = new List<YoloDetection>();
            for (int i = 0; i < numAnchors; i++)
            {
                int bestClass = 0;
                float bestScore = -1f;
                for (int c = 0; c < numClasses; c++)
                {
                    float s = raw[(4 + c) * numAnchors + i];
                    if (s > bestScore)
                    {
                        bestScore = s;
                        bestClass = c;
                    }
                }

                if (bestScore < confThreshold) continue;

                float cx = raw[0 * numAnchors + i];
                float cy = raw[1 * numAnchors + i];
                float bw = raw[2 * numAnchors + i];
                float bh = raw[3 * numAnchors + i];

                float x1 = Mathf.Clamp((cx - bw * 0.5f - padX) / r, 0f, srcW);
                float y1 = Mathf.Clamp((cy - bh * 0.5f - padY) / r, 0f, srcH);
                float x2 = Mathf.Clamp((cx + bw * 0.5f - padX) / r, 0f, srcW);
                float y2 = Mathf.Clamp((cy + bh * 0.5f - padY) / r, 0f, srcH);

                if (x2 <= x1 || y2 <= y1) continue;

                var meta = MapClassMetadata(bestClass);
                candidates.Add(new YoloDetection
                {
                    ClassId = bestClass,
                    ClassName = YoloClasses[bestClass],
                    WasteCategory = meta.wasteType,
                    LabelFr = meta.labelFr,
                    PollueurName = meta.pollueur,
                    BinName = meta.bin,
                    Confidence = Mathf.Clamp01(bestScore),
                    NormalizedRect = new Rect(x1 / srcW, y1 / srcH, (x2 - x1) / srcW, (y2 - y1) / srcH)
                });
            }

            // Greedy Non-Maximum Suppression (NMS)
            candidates.Sort((a, b) => b.Confidence.CompareTo(a.Confidence));
            for (int i = 0; i < candidates.Count; i++)
            {
                YoloDetection current = candidates[i];
                bool suppressed = false;
                for (int j = 0; j < results.Count; j++)
                {
                    if (ComputeIoU(current.NormalizedRect, results[j].NormalizedRect) > iouThreshold)
                    {
                        suppressed = true;
                        break;
                    }
                }
                if (!suppressed)
                {
                    results.Add(current);
                    if (results.Count >= 8) break;
                }
            }

            return results;
        }

        private static float ComputeIoU(Rect a, Rect b)
        {
            float xMin = Mathf.Max(a.xMin, b.xMin);
            float yMin = Mathf.Max(a.yMin, b.yMin);
            float xMax = Mathf.Min(a.xMax, b.xMax);
            float yMax = Mathf.Min(a.yMax, b.yMax);
            float interW = Mathf.Max(0f, xMax - xMin);
            float interH = Mathf.Max(0f, yMax - yMin);
            float inter = interW * interH;
            float union = a.width * a.height + b.width * b.height - inter;
            return union > 1e-5f ? inter / union : 0f;
        }

        public static (WasteType wasteType, string labelFr, string pollueur, string bin) MapClassMetadata(int classId)
        {
            switch (classId)
            {
                case 0: return (WasteType.PET, "Plastique (PET / HDPE)", "Plastikor", "Bac BLEU (Plastique)");
                case 1: return (WasteType.Aluminium, "Canette / Métal", "Canetor", "Bac JAUNE (Métal)");
                case 2: return (WasteType.Glass, "Verre", "Verrax", "Conteneur VERT (Verre)");
                case 3: return (WasteType.Cardboard, "Carton / Papier", "Kartonix", "Bac ORANGE (Carton)");
                default: return (WasteType.Organic, "Déchet Organique", "Organox", "Bac MARRON (Compost)");
            }
        }

        private void OnDestroy()
        {
            _worker?.Dispose();
            _worker = null;
            if (_letterboxRt != null)
            {
                _letterboxRt.Release();
                Destroy(_letterboxRt);
                _letterboxRt = null;
            }
            if (_blitMat != null) Destroy(_blitMat);
        }
    }
}
