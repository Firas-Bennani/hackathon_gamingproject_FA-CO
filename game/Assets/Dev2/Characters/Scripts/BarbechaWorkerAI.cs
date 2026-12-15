using UnityEngine;
using ReLoopTN.Shared;

namespace ReLoopTN.Dev2
{
    public enum WorkerBehaviorMode
    {
        CollectGarbage,
        RalliedSquad
    }

    /// <summary>
    /// Barbecha Worker AI: collects garbage & delivers to recycling centers,
    /// or rallies into a squad with the player to defeat Pollueur monsters.
    /// </summary>
    public class BarbechaWorkerAI : MonoBehaviour, IInteractable
    {
        [SerializeField] private string workerName = "Employé Barbecha";
        [SerializeField] private float baseMoveSpeed = 2.8f;
        [SerializeField] private float baseAttackDps = 12f;
        [SerializeField] private float attackRange = 1.6f;
        [SerializeField] private float pickupRange = 1.3f;
        [SerializeField] private float monsterDetectRange = 14f;

        private WorkerBehaviorMode _mode = WorkerBehaviorMode.CollectGarbage;
        private int _equipmentLevel = 1;
        private Transform _leader;
        private Vector3 _squadOffset;
        private WastePickupItem _targetWaste;
        private RecyclingCenterPoint _targetCenter;
        private PollueurEnemy _targetEnemy;
        private PollueurEnemy _priorityEnemy;
        private bool _carryingGarbage;
        private WasteType _carriedType;
        private float _carriedKg;
        private float _attackCooldown;
        private ProceduralCharacterMotion _motion;
        private ReLoopSquadSandboxController _controller;
        private Renderer _statusRingRenderer;
        private Material _statusRingMat;

        public WorkerBehaviorMode Mode => _mode;
        public int EquipmentLevel => _equipmentLevel;
        public bool IsRallied => _mode == WorkerBehaviorMode.RalliedSquad;
        public string InteractionPrompt => IsRallied ? $"{workerName} (En équipe)" : $"Rassembler {workerName}";

        private void Awake()
        {
            _motion = GetComponent<ProceduralCharacterMotion>();
            CreateStatusRing();
        }

        private void CreateStatusRing()
        {
            var ring = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            ring.name = "SquadRing";
            Destroy(ring.GetComponent<Collider>());
            ring.transform.SetParent(transform, false);
            ring.transform.localPosition = new Vector3(0f, 0.02f, 0f);
            ring.transform.localScale = new Vector3(0.75f, 0.01f, 0.75f);
            _statusRingRenderer = ring.GetComponent<Renderer>();
            Shader shader = Shader.Find("Universal Render Pipeline/Unlit") ?? Shader.Find("Unlit/Color");
            _statusRingMat = new Material(shader);
            _statusRingRenderer.sharedMaterial = _statusRingMat;
            RefreshRingVisual();
        }

        public void Initialize(ReLoopSquadSandboxController controller, string displayName, int squadIndex)
        {
            _controller = controller;
            workerName = displayName;
            float angle = squadIndex * 1.15f;
            float radius = 1.6f + (squadIndex / 6) * 0.9f;
            _squadOffset = new Vector3(Mathf.Cos(angle) * radius, 0f, Mathf.Sin(angle) * radius);
        }

        public void SetEquipmentLevel(int level)
        {
            _equipmentLevel = Mathf.Max(1, level);
            RefreshRingVisual();
        }

        public void SetRallied(bool rallied, Transform leaderTransform, PollueurEnemy priorityTarget = null)
        {
            _leader = leaderTransform;
            _mode = rallied ? WorkerBehaviorMode.RalliedSquad : WorkerBehaviorMode.CollectGarbage;
            _priorityEnemy = priorityTarget;
            _targetEnemy = priorityTarget;
            RefreshRingVisual();
        }

        public void SetPriorityTarget(PollueurEnemy priorityTarget)
        {
            _priorityEnemy = priorityTarget;
            if (_mode == WorkerBehaviorMode.RalliedSquad)
                _targetEnemy = priorityTarget;
        }

        private void RefreshRingVisual()
        {
            if (_statusRingMat == null) return;
            Color c = IsRallied
                ? new Color(1.0f, 0.55f, 0.10f)
                : (_equipmentLevel > 1 ? new Color(0.20f, 0.90f, 0.85f) : new Color(0.22f, 0.82f, 0.40f));
            _statusRingMat.color = c;
            if (_statusRingMat.HasProperty("_BaseColor")) _statusRingMat.SetColor("_BaseColor", c);
        }

        public bool CanInteract(GameObject interactor) => true;

        public void Interact(GameObject interactor)
        {
            SetRallied(!IsRallied, interactor.transform);
        }

        private float MoveSpeed => baseMoveSpeed + (_equipmentLevel - 1) * 0.45f;
        private float AttackDamagePerHit => (baseAttackDps + (_equipmentLevel - 1) * 6f) * 0.5f;

        private void Update()
        {
            if (_attackCooldown > 0f)
                _attackCooldown -= Time.deltaTime;

            if (_mode == WorkerBehaviorMode.RalliedSquad)
                UpdateRalliedSquad();
            else
                UpdateGarbageCollection();
        }

        private void UpdateRalliedSquad()
        {
            // Workers only rally to fight the Final Boss; regular small monsters are fought by the player alone
            if (_priorityEnemy != null && !_priorityEnemy.IsDefeated && _priorityEnemy.IsBoss)
                _targetEnemy = _priorityEnemy;
            else if (_targetEnemy == null || _targetEnemy.IsDefeated || !_targetEnemy.IsBoss)
                _targetEnemy = FindBossEnemy(monsterDetectRange);

            if (_targetEnemy != null)
            {
                float dist = FlatDistance(transform.position, _targetEnemy.transform.position);
                if (dist > attackRange + 0.6f)
                {
                    MoveTowards(_targetEnemy.transform.position + _squadOffset * 0.65f);
                }
                else
                {
                    FaceTarget(_targetEnemy.transform.position);
                    _motion?.SetState(MotionState.Idle);
                    if (_attackCooldown <= 0f)
                    {
                        _attackCooldown = 0.5f;
                        _motion?.TriggerAttackPulse();
                        _targetEnemy.TakeDamage(AttackDamagePerHit);
                        if (_targetEnemy.IsDefeated)
                            _controller?.NotifyMonsterDefeated(_targetEnemy);
                    }
                }
                return;
            }

            if (_leader != null)
            {
                Vector3 followPos = _leader.position + _squadOffset;
                if (FlatDistance(transform.position, followPos) > 0.65f)
                    MoveTowards(followPos);
                else
                    _motion?.SetState(MotionState.Idle);
            }
        }

        private void UpdateGarbageCollection()
        {
            if (_carryingGarbage)
            {
                if (_targetCenter == null)
                    _targetCenter = FindNearestCenter();

                if (_targetCenter == null)
                {
                    _motion?.SetState(MotionState.Idle);
                    return;
                }

                if (FlatDistance(transform.position, _targetCenter.transform.position) > 1.8f)
                {
                    MoveTowards(_targetCenter.transform.position);
                }
                else
                {
                    float earned = _targetCenter.DepositWaste(_carriedType, _carriedKg);
                    _controller?.NotifyGarbageDeposited(earned, _carriedKg);
                    _carryingGarbage = false;
                    _motion?.SetState(MotionState.Idle);
                }
                return;
            }

            if (_targetWaste == null || !_targetWaste.IsAvailable)
                _targetWaste = FindNearestWaste();

            if (_targetWaste == null)
            {
                _motion?.SetState(MotionState.Idle);
                return;
            }

            if (FlatDistance(transform.position, _targetWaste.transform.position) > pickupRange)
            {
                MoveTowards(_targetWaste.transform.position);
            }
            else
            {
                _carriedType = _targetWaste.Category;
                _carriedKg = _targetWaste.WeightKg;
                if (_targetWaste.Collect())
                    _carryingGarbage = true;
                _targetWaste = null;
            }
        }

        private void MoveTowards(Vector3 worldTarget)
        {
            Vector3 dir = worldTarget - transform.position;
            dir.y = 0f;
            if (dir.sqrMagnitude < 0.001f) return;

            dir.Normalize();

            // Soft separation from other workers so squad members fan out naturally
            Vector3 separation = Vector3.zero;
            foreach (var other in FindObjectsByType<BarbechaWorkerAI>())
            {
                if (other == this) continue;
                Vector3 away = transform.position - other.transform.position;
                away.y = 0f;
                float d = away.magnitude;
                if (d > 0.01f && d < 1.15f)
                    separation += away.normalized * ((1.15f - d) * 1.4f);
            }

            Vector3 steered = (dir + separation).normalized;
            transform.position += steered * (MoveSpeed * Time.deltaTime);
            transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(steered), Time.deltaTime * 9f);
            _motion?.SetState(MotionState.Walk);
        }

        private void FaceTarget(Vector3 worldTarget)
        {
            Vector3 dir = worldTarget - transform.position;
            dir.y = 0f;
            if (dir.sqrMagnitude > 0.001f)
                transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(dir.normalized), Time.deltaTime * 10f);
        }

        private static float FlatDistance(Vector3 a, Vector3 b)
        {
            a.y = 0f;
            b.y = 0f;
            return Vector3.Distance(a, b);
        }

        private WastePickupItem FindNearestWaste()
        {
            WastePickupItem best = null;
            float bestDist = float.MaxValue;
            foreach (var item in FindObjectsByType<WastePickupItem>())
            {
                if (!item.IsAvailable) continue;
                float d = FlatDistance(transform.position, item.transform.position);
                if (d < bestDist) { bestDist = d; best = item; }
            }
            return best;
        }

        private RecyclingCenterPoint FindNearestCenter()
        {
            RecyclingCenterPoint best = null;
            float bestDist = float.MaxValue;
            foreach (var center in FindObjectsByType<RecyclingCenterPoint>())
            {
                float d = FlatDistance(transform.position, center.transform.position);
                if (d < bestDist) { bestDist = d; best = center; }
            }
            return best;
        }

        private PollueurEnemy FindBossEnemy(float maxRange)
        {
            PollueurEnemy best = null;
            float bestDist = maxRange;
            foreach (var enemy in FindObjectsByType<PollueurEnemy>())
            {
                if (enemy.IsDefeated || !enemy.IsBoss) continue;
                float d = FlatDistance(transform.position, enemy.transform.position);
                if (d < bestDist) { bestDist = d; best = enemy; }
            }
            return best;
        }
    }
}
