using UnityEngine;
using ReLoopTN.Shared;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// Pollueur enemy (regular or final Plastic Monster boss).
    /// Grows slowly when ignored, takes damage from player & rallied Barbecha workers.
    /// </summary>
    public class PollueurEnemy : MonoBehaviour
    {
        [SerializeField] private string enemyDisplayName = "Pollueur";
        [SerializeField] private WasteType materialType = WasteType.PET;
        [SerializeField] private bool isBoss;
        [SerializeField] private float maxHp = 100f;
        [SerializeField] private float moveSpeed = 1.4f;
        [SerializeField] private float patrolRadius = 3.5f;
        [SerializeField] private float growthPerSecond = 0.004f;
        [SerializeField] private float maxGrowthMultiplier = 1.35f;
        [SerializeField] private int defeatRewardTnd = 15;

        private float _currentHp;
        private Vector3 _spawnOrigin;
        private Vector3 _patrolTarget;
        private Vector3 _initialScale;
        private float _growthMultiplier = 1f;
        private float _hitFlashTimer;
        private bool _isDefeated;
        private bool _isSelected;
        private ProceduralCharacterMotion _motion;
        private GameObject _selectionRing;

        public string DisplayName => enemyDisplayName;
        public WasteType MaterialType => materialType;
        public bool IsBoss => isBoss;
        public float MaxHp => maxHp;
        public float CurrentHp => _currentHp;
        public float HpRatio => maxHp > 0f ? Mathf.Clamp01(_currentHp / maxHp) : 0f;
        public bool IsDefeated => _isDefeated;
        public bool IsSelected => _isSelected;
        public int DefeatRewardTnd => defeatRewardTnd;

        private void Awake()
        {
            _currentHp = maxHp;
            _spawnOrigin = transform.position;
            _initialScale = transform.localScale;
            _motion = GetComponent<ProceduralCharacterMotion>();
            PickNewPatrolPoint();
            CreateSelectionRing();

            var hpBar = GetComponent<WorldHealthBar>() ?? gameObject.AddComponent<WorldHealthBar>();
            hpBar.Initialize(this, isBoss ? 2.65f : 1.45f, isBoss ? 1.5f : 1.0f);
        }

        private void CreateSelectionRing()
        {
            _selectionRing = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            _selectionRing.name = "TargetSelectionRing";
            Destroy(_selectionRing.GetComponent<Collider>());
            _selectionRing.transform.SetParent(transform, false);
            _selectionRing.transform.localPosition = new Vector3(0f, 0.03f, 0f);
            float diameter = isBoss ? 2.6f : 1.35f;
            _selectionRing.transform.localScale = new Vector3(diameter, 0.015f, diameter);

            var rend = _selectionRing.GetComponent<Renderer>();
            Shader shader = Shader.Find("Universal Render Pipeline/Unlit") ?? Shader.Find("Unlit/Color");
            var mat = new Material(shader);
            Color col = new Color(1f, 0.22f, 0.15f);
            mat.color = col;
            if (mat.HasProperty("_BaseColor")) mat.SetColor("_BaseColor", col);
            rend.sharedMaterial = mat;
            _selectionRing.SetActive(false);
        }

        public void SetSelected(bool selected)
        {
            _isSelected = selected && !_isDefeated;
            if (_selectionRing != null)
                _selectionRing.SetActive(_isSelected);
        }

        public void Configure(string displayName, WasteType material, bool boss, float hp, int rewardTnd)
        {
            enemyDisplayName = displayName;
            materialType = material;
            isBoss = boss;
            maxHp = hp;
            _currentHp = hp;
            defeatRewardTnd = rewardTnd;
        }

        public void TakeDamage(float amount)
        {
            if (_isDefeated || amount <= 0f) return;

            _currentHp = Mathf.Max(0f, _currentHp - amount);
            _hitFlashTimer = 0.14f;
            _motion?.TriggerAttackPulse();
            Dev2AudioManager.Instance?.PlayHit();
            GameplayVfxSpawner.SpawnBurst(transform.position + Vector3.up * (isBoss ? 0.6f : 0.2f), new Color(1f, 0.65f, 0.15f), 10, 3.0f, 0.13f);

            if (_currentHp <= 0f)
            {
                Defeat();
            }
        }

        private void Defeat()
        {
            _isDefeated = true;
            _motion?.SetState(MotionState.Defeated);
            GameplayVfxSpawner.SpawnBurst(
                transform.position + Vector3.up * 0.5f,
                new Color(0.25f, 0.95f, 0.45f),
                isBoss ? 45 : 22,
                isBoss ? 5.5f : 3.8f,
                isBoss ? 0.22f : 0.15f);
            GameEvents.RaisePollueurDefeated(enemyDisplayName);
            GameEvents.RaiseCitizenPointsAwarded(isBoss ? 250 : 50);
            Destroy(gameObject, 0.85f);
        }

        private void Update()
        {
            if (_isDefeated) return;

            // Slow growth when left active in the neighborhood
            if (_growthMultiplier < maxGrowthMultiplier && _currentHp > maxHp * 0.9f)
            {
                _growthMultiplier = Mathf.Min(maxGrowthMultiplier, _growthMultiplier + growthPerSecond * Time.deltaTime);
                transform.localScale = _initialScale * _growthMultiplier;
            }

            // Simple patrol movement
            Vector3 toTarget = _patrolTarget - transform.position;
            toTarget.y = 0f;
            if (toTarget.sqrMagnitude < 0.25f)
            {
                PickNewPatrolPoint();
                _motion?.SetState(MotionState.Idle);
            }
            else
            {
                Vector3 dir = toTarget.normalized;
                transform.position += dir * (moveSpeed * Time.deltaTime);
                transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(dir), Time.deltaTime * 5f);
                _motion?.SetState(MotionState.Walk);
            }

            if (_hitFlashTimer > 0f)
            {
                _hitFlashTimer -= Time.deltaTime;
                float pulse = 1f + Mathf.Sin((_hitFlashTimer / 0.14f) * Mathf.PI) * 0.08f;
                transform.localScale = _initialScale * (_growthMultiplier * pulse);
            }
        }

        private void PickNewPatrolPoint()
        {
            Vector2 rnd = Random.insideUnitCircle * patrolRadius;
            _patrolTarget = _spawnOrigin + new Vector3(rnd.x, 0f, rnd.y);
        }
    }
}
