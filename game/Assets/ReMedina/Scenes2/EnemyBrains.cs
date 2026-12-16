// ReMedina — enemy behaviours on top of Amal's PollueurEnemy: evil spirits (S4, rare light attacks) and the weekly boss (S5)
using ReLoopTN.Dev2;
using UnityEngine;

namespace ReMedina.Scenes2
{
    /// S4 evil spirit: attacks the player NOT often (every 6–8 s), light damage, dodgeable glob.
    public class SpiritBrain : EnemyBrain
    {
        public float MinInterval = 6f, MaxInterval = 8f, Damage = 5f, Range = 16f;
        float _next;
        ProceduralCharacterMotion _motion;

        void Start()
        {
            _motion = GetComponent<ProceduralCharacterMotion>();
            _next = Time.time + Random.Range(MinInterval * 0.6f, MaxInterval);
        }

        void Update()
        {
            if (!Alive || !Active || Target == null || Target.Dead) return;
            if (Time.time < _next) return;
            _next = Time.time + Random.Range(MinInterval, MaxInterval);
            if ((Target.transform.position - transform.position).sqrMagnitude > Range * Range) return;
            _motion?.TriggerAttackPulse();
            Popup("!", new Color(1f, 0.5f, 0.2f));
            ThrownGlob.Throw(transform.position + Vector3.up * 1.2f, Target.transform.position, Target, Damage,
                new Color(0.35f, 0.3f, 0.22f), 1.2f, 0.4f);
        }
    }

    /// S5 boss: harder to hit (guarded except in short openings after each attack, dodges), attacks MORE often.
    public class BossBrain : EnemyBrain
    {
        public override bool IsBoss => true;
        public float MinInterval = 2.4f, MaxInterval = 3.4f;
        public float GlobDamage = 6f, SlamDamage = 14f, SlamRadius = 2.4f;
        public float OpeningSeconds = 1.6f;
        public float DodgeInOpening = 0.2f;
        float _next, _openUntil;
        int _attackNo;
        ProceduralCharacterMotion _motion;
        GameObject _openRing;
        public bool Open => Time.time < _openUntil;

        void Start()
        {
            _motion = GetComponent<ProceduralCharacterMotion>();
            _next = Time.time + 2.5f;
            _openRing = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            _openRing.name = "OpeningRing";
            Destroy(_openRing.GetComponent<Collider>());
            _openRing.transform.SetParent(transform, false);
            _openRing.transform.localPosition = new Vector3(0, 0.05f, 0);
            _openRing.transform.localScale = new Vector3(3.4f, 0.02f, 3.4f);
            _openRing.GetComponent<Renderer>().sharedMaterial = S2Fx.TransparentMat(new Color(0.3f, 1f, 0.4f, 0.45f));
            _openRing.SetActive(false);
        }

        void Update()
        {
            if (_openRing != null) _openRing.SetActive(Alive && Open);
            if (!Alive || !Active || Target == null || Target.Dead) return;

            // Drift towards the player so the fight stays close.
            Vector3 to = Target.transform.position - transform.position; to.y = 0;
            if (to.magnitude > 5f) transform.position += to.normalized * 1.6f * Time.deltaTime;
            var gp = transform.position; gp.y = Mathf.MoveTowards(gp.y, Target.transform.position.y, 4f * Time.deltaTime); transform.position = gp;

            if (Time.time < _next) return;
            _next = Time.time + Random.Range(MinInterval, MaxInterval);
            _motion?.TriggerAttackPulse();
            _attackNo++;
            if (_attackNo % 3 == 0) StartCoroutine(Slam(Target.transform.position));
            else
            {
                Popup("!!", new Color(1f, 0.3f, 0.2f));
                for (int i = -1; i <= 1; i++)
                {
                    Vector3 side = Vector3.Cross(Vector3.up, to.normalized) * i * 2.2f;
                    var g = ThrownGlob.Throw(transform.position + Vector3.up * 2.2f, Target.transform.position + side, Target, GlobDamage,
                        new Color(0.25f, 0.55f, 0.85f), 1.0f, 0.55f);
                    g.Source = "boss"; g.Radius = 1.0f;
                }
                _openUntil = Time.time + 1.0f + OpeningSeconds;
            }
        }

        System.Collections.IEnumerator Slam(Vector3 at)
        {
            var ring = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            ring.name = "SlamWarning";
            Destroy(ring.GetComponent<Collider>());
            ring.transform.position = at + Vector3.up * 0.04f;
            ring.GetComponent<Renderer>().sharedMaterial = S2Fx.TransparentMat(new Color(1f, 0.15f, 0.1f, 0.4f));
            float t = 0;
            while (t < 1.1f)
            {
                t += Time.deltaTime;
                float d = SlamRadius * 2f * Mathf.Clamp01(t / 1.1f);
                ring.transform.localScale = new Vector3(d, 0.01f, d);
                yield return null;
            }
            GameplayVfxSpawner.SpawnBurst(at, new Color(0.4f, 0.6f, 1f), 30, 6f, 0.2f);
            if (Target != null)
            {
                var dd = Target.transform.position - at; dd.y = 0;
                if (dd.magnitude <= SlamRadius) Target.TakeDamage(SlamDamage, "boss");
            }
            Destroy(ring);
            _openUntil = Time.time + OpeningSeconds;
        }

        public override bool ReceiveHit(float damage, bool special)
        {
            if (!Alive) return false;
            if (!Open)
            {
                if (special) { Enemy.TakeDamage(damage * 0.5f); return true; }
                Dodge("ESQUIVE ! Attends l'ouverture");
                return false;
            }
            if (!special && Random.value < DodgeInOpening) { Dodge("ESQUIVE !"); return false; }
            Enemy.TakeDamage(damage);
            return true;
        }

        void Dodge(string msg)
        {
            Popup(msg, new Color(0.8f, 0.85f, 1f));
            Vector3 away = transform.position - Target.transform.position; away.y = 0;
            Vector3 side = Vector3.Cross(Vector3.up, away.normalized) * (Random.value < 0.5f ? -1 : 1);
            transform.position += side * 1.2f + away.normalized * 0.5f;
            GameplayVfxSpawner.SpawnBurst(transform.position, new Color(0.8f, 0.85f, 1f), 8, 2f, 0.1f);
        }
    }
}
