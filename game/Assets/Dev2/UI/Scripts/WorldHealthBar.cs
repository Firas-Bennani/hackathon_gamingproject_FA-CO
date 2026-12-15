using UnityEngine;
using UnityEngine.UI;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// Clean billboarded world-space health bar attached to Pollueur enemies and Boss.
    /// </summary>
    public class WorldHealthBar : MonoBehaviour
    {
        private PollueurEnemy _enemy;
        private Image _fillImage;
        private Text _labelText;
        private Transform _canvasTransform;
        private Camera _cam;

        public void Initialize(PollueurEnemy enemy, float heightOffset, float widthScale)
        {
            _enemy = enemy;
            _cam = Camera.main;

            var canvasGo = new GameObject("WorldHP_Canvas");
            canvasGo.transform.SetParent(transform, false);
            canvasGo.transform.localPosition = new Vector3(0f, heightOffset, 0f);
            _canvasTransform = canvasGo.transform;

            var canvas = canvasGo.AddComponent<Canvas>();
            canvas.renderMode = RenderMode.WorldSpace;
            var rt = canvas.GetComponent<RectTransform>();
            rt.sizeDelta = new Vector2(180f, 34f);
            rt.localScale = Vector3.one * (0.008f * widthScale);

            var bgGo = new GameObject("Bg");
            bgGo.transform.SetParent(canvasGo.transform, false);
            var bg = bgGo.AddComponent<Image>();
            bg.color = new Color(0.08f, 0.08f, 0.10f, 0.85f);
            Stretch(bg.rectTransform);

            var fillGo = new GameObject("Fill");
            fillGo.transform.SetParent(bgGo.transform, false);
            _fillImage = fillGo.AddComponent<Image>();
            _fillImage.color = enemy.IsBoss ? new Color(0.95f, 0.28f, 0.22f) : new Color(0.95f, 0.62f, 0.12f);
            _fillImage.type = Image.Type.Filled;
            _fillImage.fillMethod = Image.FillMethod.Horizontal;
            var frt = _fillImage.rectTransform;
            frt.anchorMin = new Vector2(0.03f, 0.15f);
            frt.anchorMax = new Vector2(0.97f, 0.52f);
            frt.offsetMin = Vector2.zero;
            frt.offsetMax = Vector2.zero;

            var txtGo = new GameObject("Label");
            txtGo.transform.SetParent(bgGo.transform, false);
            _labelText = txtGo.AddComponent<Text>();
            _labelText.font = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
            _labelText.fontSize = 14;
            _labelText.fontStyle = FontStyle.Bold;
            _labelText.alignment = TextAnchor.MiddleCenter;
            _labelText.color = Color.white;
            _labelText.text = enemy.DisplayName;
            var trt = _labelText.rectTransform;
            trt.anchorMin = new Vector2(0f, 0.52f);
            trt.anchorMax = new Vector2(1f, 1f);
            trt.offsetMin = Vector2.zero;
            trt.offsetMax = Vector2.zero;
        }

        private void LateUpdate()
        {
            if (_enemy == null || _enemy.IsDefeated)
            {
                if (_canvasTransform != null) _canvasTransform.gameObject.SetActive(false);
                return;
            }

            if (_cam == null) _cam = Camera.main;
            if (_cam != null && _canvasTransform != null)
            {
                _canvasTransform.rotation = Quaternion.LookRotation(_canvasTransform.position - _cam.transform.position);
            }

            if (_fillImage != null)
            {
                _fillImage.fillAmount = _enemy.HpRatio;
            }
        }

        private static void Stretch(RectTransform rt)
        {
            rt.anchorMin = Vector2.zero;
            rt.anchorMax = Vector2.one;
            rt.offsetMin = Vector2.zero;
            rt.offsetMax = Vector2.zero;
        }
    }
}
