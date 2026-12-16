// ReMedina — player side of the S4/S5 fights: health, attack, special ability (cooldown), shield (block), combat HUD
using System;
using ReLoopTN.Dev2;
using ReLoopTN.Player;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.UI;

namespace ReMedina.Scenes2
{
    /// Gear bought in the S5 shop. Static so a retry after a lost fight keeps what was paid for.
    public static class Loadout
    {
        public static int SwordLevel;      // 0..2, +damage
        public static bool HasAbility;     // special attack
        public static bool HasShield;      // block
        public static int SpentPlayer, SpentNeighbourhood;
        public static int Week = -1;       // gear is per week
        public static void ResetIfNewWeek(int week)
        {
            if (Week == week) return;
            Week = week; SwordLevel = 0; HasAbility = false; HasShield = false; SpentPlayer = 0; SpentNeighbourhood = 0;
        }
    }

    /// Anything the player can hit. The boss overrides ReceiveHit to dodge.
    public class EnemyBrain : MonoBehaviour
    {
        public PollueurEnemy Enemy;
        public PlayerCombat Target;
        public bool Active = true;
        public virtual bool IsBoss => false;
        public bool Alive => Enemy != null && !Enemy.IsDefeated;

        /// Returns true when the hit landed.
        public virtual bool ReceiveHit(float damage, bool special)
        {
            if (!Alive) return false;
            Enemy.TakeDamage(damage);
            return true;
        }

        protected void Popup(string text, Color color)
        {
            if (Target != null) Target.WorldPopup(transform.position + Vector3.up * (IsBoss ? 3.2f : 2.0f), text, color);
        }
    }

    public class PlayerCombat : MonoBehaviour
    {
        public float MaxHp = 100f;
        public float Hp = 100f;
        public float BaseDamage = 22f;
        public float AttackRange = 3.4f;
        public float AttackCooldown = 0.45f;
        public float AbilityCooldown = 9f;
        public float ShieldDuration = 2.0f, ShieldCooldown = 5f;
        public bool AllowAbility, AllowShield;
        public bool Dead => Hp <= 0f;
        public bool Shielding => _shieldTimer > 0f;
        public Action OnDied;
        public Canvas Hud;

        float _atkCd, _abilityCd, _shieldTimer, _shieldCd, _hurtFlash;
        Image _hpFill, _flash;
        Button _abilityBtn, _shieldBtn;
        Text _hpText;
        GameObject _shieldBubble;
        CitizenPlayerController _ctrl;

        public float Damage => BaseDamage + Loadout.SwordLevel * 14f;

        public static PlayerCombat Attach(GameObject player, Canvas hud, bool ability, bool shield)
        {
            var pc = player.GetComponent<PlayerCombat>() ?? player.AddComponent<PlayerCombat>();
            pc.Hud = hud;
            pc.AllowAbility = ability;
            pc.AllowShield = shield;
            pc.BuildHud();
            return pc;
        }

        void Awake() { _ctrl = GetComponent<CitizenPlayerController>(); }

        void BuildHud()
        {
            if (Hud == null) return;
            var t = Hud.transform;
            // HP bar top-left
            S2Ui.Label(t, "Santé", 30, new Vector2(0, 1), new Vector2(300, 44), new Vector2(40, -30), TextAnchor.MiddleLeft);
            _hpFill = S2Ui.Bar(t, "PlayerHP", new Vector2(0, 1), new Vector2(520, 46), new Vector2(40, -80), new Color(0.25f, 0.85f, 0.4f));
            _hpText = S2Ui.Label(_hpFill.transform.parent, "100", 28, new Vector2(0.5f, 0.5f), new Vector2(500, 44), Vector2.zero);
            // Red damage flash
            _flash = S2Ui.FullScreen(t, "HurtFlash", new Color(1, 0, 0, 0));
            _flash.raycastTarget = false;
            _flash.transform.SetAsFirstSibling();
            // Buttons bottom-right (big touch targets)
            S2Ui.Button(t, "ATTAQUE", new Vector2(1, 0), new Vector2(300, 200), new Vector2(-60, 60), S2Ui.Red, Attack, 40);
            if (AllowAbility) _abilityBtn = S2Ui.Button(t, "SPÉCIAL", new Vector2(1, 0), new Vector2(240, 150), new Vector2(-380, 60), S2Ui.Ochre, Ability, 34);
            if (AllowShield) _shieldBtn = S2Ui.Button(t, "BOUCLIER", new Vector2(1, 0), new Vector2(240, 150), new Vector2(-60, 290), S2Ui.Teal, Shield, 34);
            S2Ui.Label(t, "Clavier: WASD bouger · F attaque" + (AllowAbility ? " · Q spécial" : "") + (AllowShield ? " · R bouclier" : ""),
                22, new Vector2(1, 0), new Vector2(760, 36), new Vector2(-60, 18), TextAnchor.MiddleRight, new Color(1, 1, 1, 0.7f));
        }

        void Update()
        {
            float dt = Time.deltaTime;
            _atkCd -= dt; _abilityCd -= dt; _shieldCd -= dt;
            if (_shieldTimer > 0f) { _shieldTimer -= dt; if (_shieldTimer <= 0f && _shieldBubble != null) _shieldBubble.SetActive(false); }

            var kb = Keyboard.current;
            if (kb != null && !Dead)
            {
                if (kb.fKey.wasPressedThisFrame) Attack();
                if (kb.qKey.wasPressedThisFrame) Ability();
                if (kb.rKey.wasPressedThisFrame) Shield();
            }

            if (_hpFill != null) _hpFill.fillAmount = Mathf.Clamp01(Hp / MaxHp);
            if (_hpText != null) _hpText.text = Mathf.CeilToInt(Mathf.Max(0, Hp)) + " / " + Mathf.RoundToInt(MaxHp);
            if (_flash != null)
            {
                _hurtFlash = Mathf.MoveTowards(_hurtFlash, 0f, dt * 1.8f);
                _flash.color = new Color(1, 0.1f, 0.05f, _hurtFlash * 0.45f);
            }
            if (_abilityBtn != null)
            {
                _abilityBtn.interactable = _abilityCd <= 0f;
                S2Ui.SetButtonText(_abilityBtn, _abilityCd > 0f ? "SPÉCIAL " + Mathf.CeilToInt(_abilityCd) + "s" : "SPÉCIAL");
            }
            if (_shieldBtn != null)
            {
                _shieldBtn.interactable = _shieldCd <= 0f;
                S2Ui.SetButtonText(_shieldBtn, Shielding ? "BLOQUE !" : _shieldCd > 0f ? "BOUCLIER " + Mathf.CeilToInt(_shieldCd) + "s" : "BOUCLIER");
            }
        }

        EnemyBrain NearestEnemy(float range)
        {
            EnemyBrain best = null; float bestD = range * range;
            foreach (var e in FindObjectsByType<EnemyBrain>(FindObjectsSortMode.None))
            {
                if (!e.Alive || !e.Active) continue;
                float reach = e.IsBoss ? range + 1.4f : range;
                float d = (e.transform.position - transform.position).sqrMagnitude;
                if (d <= reach * reach && (best == null || d < bestD)) { best = e; bestD = d; }
            }
            return best;
        }

        public void Attack()
        {
            if (Dead || _atkCd > 0f) return;
            _atkCd = AttackCooldown;
            _ctrl?.PlayInteractAnimation();
            var target = NearestEnemy(AttackRange);
            Vector3 front = transform.position + transform.forward * 1.1f + Vector3.up * 0.6f;
            if (target == null)
            {
                GameplayVfxSpawner.SpawnBurst(front, new Color(0.8f, 0.9f, 1f), 6, 2f, 0.08f);
                WorldPopup(transform.position + Vector3.up * 2.2f, "Trop loin !", Color.white);
                return;
            }
            Face(target.transform.position);
            GameplayVfxSpawner.SpawnBurst(Vector3.Lerp(transform.position, target.transform.position, 0.6f) + Vector3.up * 0.5f,
                new Color(0.6f, 0.95f, 1f), 12, 3.5f, 0.1f);
            if (target.ReceiveHit(Damage, false)) WorldPopup(target.transform.position + Vector3.up * 2.4f, "-" + Mathf.RoundToInt(Damage), new Color(1f, 0.85f, 0.3f));
        }

        public void Ability()
        {
            if (Dead || !AllowAbility || _abilityCd > 0f) return;
            _abilityCd = AbilityCooldown;
            _ctrl?.PlayInteractAnimation();
            GameplayVfxSpawner.SpawnBurst(transform.position + Vector3.up * 0.3f, new Color(0.3f, 1f, 0.55f), 50, 7f, 0.2f);
            float dmg = Damage * 2.6f;
            foreach (var e in FindObjectsByType<EnemyBrain>(FindObjectsSortMode.None))
            {
                if (!e.Alive) continue;
                float reach = AttackRange * 2.2f + (e.IsBoss ? 1.4f : 0f);
                if ((e.transform.position - transform.position).sqrMagnitude <= reach * reach && e.ReceiveHit(dmg, true))
                    WorldPopup(e.transform.position + Vector3.up * 2.6f, "SPÉCIAL -" + Mathf.RoundToInt(dmg), new Color(0.4f, 1f, 0.5f));
            }
        }

        public void Shield()
        {
            if (Dead || !AllowShield || _shieldCd > 0f) return;
            _shieldTimer = ShieldDuration;
            _shieldCd = ShieldCooldown;
            if (_shieldBubble == null)
            {
                _shieldBubble = GameObject.CreatePrimitive(PrimitiveType.Sphere);
                _shieldBubble.name = "ShieldBubble";
                Destroy(_shieldBubble.GetComponent<Collider>());
                _shieldBubble.transform.SetParent(transform, false);
                _shieldBubble.transform.localPosition = Vector3.up * 0.95f;
                _shieldBubble.transform.localScale = new Vector3(1.6f, 2.1f, 1.6f);
                _shieldBubble.GetComponent<Renderer>().sharedMaterial = S2Fx.TransparentMat(new Color(0.3f, 0.8f, 1f, 0.28f));
            }
            _shieldBubble.SetActive(true);
        }

        public void TakeDamage(float amount, string source)
        {
            if (Dead) return;
            if (Shielding)
            {
                amount *= 0.1f;
                WorldPopup(transform.position + Vector3.up * 2.4f, "BLOQUÉ", new Color(0.5f, 0.9f, 1f));
            }
            Hp = Mathf.Max(0f, Hp - amount);
            _hurtFlash = Shielding ? 0.2f : 1f;
            GameplayVfxSpawner.SpawnBurst(transform.position + Vector3.up * 0.7f, new Color(1f, 0.3f, 0.2f), 8, 2.5f, 0.1f);
            if (Hp <= 0f)
            {
                _ctrl?.SetControlsEnabled(false);
                OnDied?.Invoke();
            }
        }

        public void Heal(float amount) { Hp = Mathf.Min(MaxHp, Hp + amount); }

        void Face(Vector3 p)
        {
            Vector3 d = p - transform.position; d.y = 0;
            if (d.sqrMagnitude > 0.01f) transform.rotation = Quaternion.LookRotation(d);
        }

        public void WorldPopup(Vector3 pos, string text, Color color) => S2Fx.Popup(pos, text, color);
    }
}
