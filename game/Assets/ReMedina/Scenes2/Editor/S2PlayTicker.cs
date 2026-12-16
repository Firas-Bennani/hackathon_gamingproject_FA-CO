// ReMedina — editor helper for automated play-mode tests: keeps the player loop ticking while the editor is unfocused
using UnityEditor;

namespace ReMedina.Scenes2.EditorTools
{
    public static class S2PlayTicker
    {
        static bool _on;
        public static string Enable()
        {
            if (!_on) { EditorApplication.update += Tick; _on = true; }
            return "ticker on";
        }
        public static string Disable()
        {
            if (_on) { EditorApplication.update -= Tick; _on = false; }
            return "ticker off";
        }
        static void Tick()
        {
            if (EditorApplication.isPlaying && !EditorApplication.isPaused && !UnityEditorInternal.InternalEditorUtility.isApplicationActive) EditorApplication.QueuePlayerLoopUpdate();
        }
    }
}
