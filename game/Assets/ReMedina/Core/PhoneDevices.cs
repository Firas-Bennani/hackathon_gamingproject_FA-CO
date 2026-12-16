// ReMedina — device helpers: PhoneCamera (WebCamTexture -> JPEG, editor/no-camera fallback image) and PhoneGps (Input.location, demo fallback).
using System;
using System.Collections;
using UnityEngine;
using UnityEngine.UI;
#if UNITY_ANDROID
using UnityEngine.Android;
#endif

namespace ReMedina
{
    public static class PhoneCamera
    {
        public static WebCamTexture Tex { get; private set; }
        public static bool UsingFallback { get; private set; }
        private static int _sample;

        /// <summary>Starts the camera (back camera by default, front for a selfie) and shows it in preview (optional).
        /// In the editor / without a camera, shows a sample photo from ReLoopTN/Resources/YoloSamples.</summary>
        public static void Start(RawImage preview, bool front = false)
        {
            Stop();
#if UNITY_ANDROID && !UNITY_EDITOR
            if (!Permission.HasUserAuthorizedPermission(Permission.Camera)) Permission.RequestUserPermission(Permission.Camera);
#endif
            UsingFallback = true;
#if !UNITY_EDITOR
            try
            {
                var devices = WebCamTexture.devices;
                if (devices != null && devices.Length > 0)
                {
                    string name = devices[0].name;
                    foreach (var d in devices) if (d.isFrontFacing == front) { name = d.name; break; }
                    Tex = new WebCamTexture(name, 1280, 720, 30);
                    Tex.Play();
                    UsingFallback = false;
                }
            }
            catch (Exception e) { Debug.LogWarning("[ReMedina] camera: " + e.Message); Tex = null; }
#endif
            if (preview != null)
            {
                preview.texture = UsingFallback ? (Texture)SampleTexture() : Tex;
                if (!UsingFallback && Tex != null) preview.rectTransform.localEulerAngles = new Vector3(0, 0, -Tex.videoRotationAngle);
            }
        }

        public static void Stop()
        {
            if (Tex != null) { try { Tex.Stop(); } catch { } Tex = null; }
        }

        public static Texture2D SampleTexture()
        {
            var all = Resources.LoadAll<Texture2D>("YoloSamples");
            if (all == null || all.Length == 0) return Texture2D.grayTexture;
            return all[(_sample++) % all.Length];
        }

        /// <summary>Grabs the current frame as JPEG (quality 75, max 1280 px). Works with non-readable textures.</summary>
        public static byte[] CaptureJpg(int quality = 75)
        {
            Texture src = (!UsingFallback && Tex != null && Tex.isPlaying && Tex.width > 16) ? (Texture)Tex : SampleTexture();
            return ToJpg(src, quality);
        }

        public static byte[] ToJpg(Texture src, int quality = 75, int maxSide = 1280)
        {
            if (src == null) return null;
            float k = Mathf.Min(1f, (float)maxSide / Mathf.Max(src.width, src.height));
            int w = Mathf.Max(8, Mathf.RoundToInt(src.width * k)), h = Mathf.Max(8, Mathf.RoundToInt(src.height * k));
            var rt = RenderTexture.GetTemporary(w, h, 0, RenderTextureFormat.ARGB32);
            var prev = RenderTexture.active;
            Graphics.Blit(src, rt);
            RenderTexture.active = rt;
            var tex = new Texture2D(w, h, TextureFormat.RGB24, false);
            tex.ReadPixels(new Rect(0, 0, w, h), 0, 0);
            tex.Apply();
            RenderTexture.active = prev;
            RenderTexture.ReleaseTemporary(rt);
            byte[] jpg = tex.EncodeToJPG(quality);
            UnityEngine.Object.Destroy(tex);
            return jpg;
        }
    }

    public static class PhoneGps
    {
        // Demo fallback: Bab Souika, Tunis medina (seed neighbourhood)
        public const double DemoLat = 36.8065, DemoLon = 10.1660;
        public static double Lat = DemoLat, Lon = DemoLon;
        public static bool IsReal { get; private set; }

        /// <summary>Gets a position (max ~8 s). done(lat, lon, real). Always answers (demo coords on failure).</summary>
        public static void Get(Action<double, double, bool> done)
        {
            RM.Ensure();
            RM.Api.StartCoroutine(Run(done));
        }

        private static IEnumerator Run(Action<double, double, bool> done)
        {
#if UNITY_ANDROID && !UNITY_EDITOR
            if (!Permission.HasUserAuthorizedPermission(Permission.FineLocation))
            {
                Permission.RequestUserPermission(Permission.FineLocation);
                float w0 = Time.realtimeSinceStartup;
                while (!Permission.HasUserAuthorizedPermission(Permission.FineLocation) && Time.realtimeSinceStartup - w0 < 6f) yield return null;
            }
#endif
            bool ok = false;
#if !UNITY_EDITOR
            LocationService loc = null;
            try { loc = Input.location; if (loc.isEnabledByUser) loc.Start(10f, 5f); else loc = null; }
            catch (Exception e) { Debug.LogWarning("[ReMedina] gps: " + e.Message); loc = null; }
            if (loc != null)
            {
                float t0 = Time.realtimeSinceStartup;
                while (loc.status == LocationServiceStatus.Initializing && Time.realtimeSinceStartup - t0 < 8f) yield return null;
                if (loc.status == LocationServiceStatus.Running)
                {
                    Lat = loc.lastData.latitude; Lon = loc.lastData.longitude; ok = true;
                }
                try { loc.Stop(); } catch { }
            }
#endif
            IsReal = ok;
            if (!ok) { Lat = DemoLat; Lon = DemoLon; }
            done?.Invoke(Lat, Lon, ok);
            yield break;
        }
    }
}
