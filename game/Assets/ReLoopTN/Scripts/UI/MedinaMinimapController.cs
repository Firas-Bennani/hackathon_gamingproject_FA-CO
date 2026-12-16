using UnityEngine;
using UnityEngine.UI;

namespace ReLoopTN.UI
{
    /// <summary>
    /// Lightweight top-down orthographic minimap camera rendering to a RenderTexture
    /// for PC and low-end Android devices.
    /// </summary>
    public class MedinaMinimapController : MonoBehaviour
    {
        [SerializeField] private Transform target;
        [SerializeField] private float height = 55f;
        [SerializeField] private float orthoSize = 34f;
        [SerializeField] private RawImage minimapDisplay;

        private Camera _minimapCamera;
        private RenderTexture _renderTexture;

        public void SetTarget(Transform playerTransform) => target = playerTransform;

        public void Setup(RawImage displayImage)
        {
            minimapDisplay = displayImage;
            EnsureCameraAndTexture();
        }

        private void Awake()
        {
            EnsureCameraAndTexture();
        }

        private void EnsureCameraAndTexture()
        {
            if (_renderTexture == null)
            {
                _renderTexture = new RenderTexture(256, 256, 16, RenderTextureFormat.ARGB32)
                {
                    name = "RT_MedinaMinimap"
                };
            }

            if (_minimapCamera == null)
            {
                var camObj = new GameObject("MinimapCamera");
                camObj.transform.SetParent(transform, false);
                _minimapCamera = camObj.AddComponent<Camera>();
                _minimapCamera.orthographic = true;
                _minimapCamera.orthographicSize = orthoSize;
                _minimapCamera.nearClipPlane = 1f;
                _minimapCamera.farClipPlane = 80f;
                _minimapCamera.allowHDR = false;
                _minimapCamera.allowMSAA = false;
                _minimapCamera.clearFlags = CameraClearFlags.SolidColor;
                _minimapCamera.backgroundColor = new Color(0.12f, 0.16f, 0.2f, 1f);
                _minimapCamera.targetTexture = _renderTexture;
                camObj.transform.eulerAngles = new Vector3(90f, 0f, 0f);
            }

            if (minimapDisplay != null)
                minimapDisplay.texture = _renderTexture;
        }

        private void LateUpdate()
        {
            if (_minimapCamera == null)
                return;

            Vector3 followPos = target != null ? target.position : new Vector3(0f, 0f, 18f);
            _minimapCamera.transform.position = new Vector3(followPos.x, height, followPos.z);
        }

        private void OnDestroy()
        {
            if (_renderTexture != null)
            {
                _renderTexture.Release();
                Destroy(_renderTexture);
            }
        }
    }
}
