using UnityEngine;
using Unity.Scripting.LifecycleManagement;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// Lightweight procedural URP particle bursts for pickups, combat hits, upgrades, and boss defeat.
    /// </summary>
    [AutoStaticsCleanup]
    public static partial class GameplayVfxSpawner
    {
        private static Material _particleMat;

        public static void SpawnBurst(Vector3 position, Color color, int count = 14, float speed = 3.2f, float size = 0.14f)
        {
            var go = new GameObject("VFX_Burst");
            go.transform.position = position + Vector3.up * 0.5f;

            var ps = go.AddComponent<ParticleSystem>();
            ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = ps.main;
            main.duration = 0.5f;
            main.loop = false;
            main.startLifetime = new ParticleSystem.MinMaxCurve(0.35f, 0.7f);
            main.startSpeed = new ParticleSystem.MinMaxCurve(speed * 0.5f, speed);
            main.startSize = new ParticleSystem.MinMaxCurve(size * 0.6f, size * 1.2f);
            main.startColor = color;
            main.gravityModifier = 0.65f;
            main.playOnAwake = false;

            var emission = ps.emission;
            emission.enabled = true;
            emission.SetBursts(new[] { new ParticleSystem.Burst(0f, (short)count) });
            emission.rateOverTime = 0f;

            var shape = ps.shape;
            shape.shapeType = ParticleSystemShapeType.Sphere;
            shape.radius = 0.25f;

            var renderer = go.GetComponent<ParticleSystemRenderer>();
            renderer.sharedMaterial = GetParticleMaterial();

            ps.Play();
            Object.Destroy(go, 1.5f);
        }

        private static Material GetParticleMaterial()
        {
            if (_particleMat != null) return _particleMat;
            Shader shader = Shader.Find("Universal Render Pipeline/Particles/Unlit")
                         ?? Shader.Find("Particles/Standard Unlit")
                         ?? Shader.Find("Sprites/Default");
            _particleMat = new Material(shader);
            _particleMat.color = Color.white;
            return _particleMat;
        }
    }
}
