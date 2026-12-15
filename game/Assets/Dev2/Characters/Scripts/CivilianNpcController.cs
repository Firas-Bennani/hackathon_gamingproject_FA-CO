using UnityEngine;
using ReLoopTN.Shared;

namespace ReLoopTN.Dev2
{
    public enum NpcAgeGroup
    {
        Child,
        Teenager,
        YoungAdult,
        MiddleAged,
        Elderly
    }

    public enum NpcActivityState
    {
        Walking,
        Talking,
        Standing,
        Sitting,
        ReactingToPollution,
        Celebrating
    }

    /// <summary>
    /// Modular Tunisian Civilian NPC controller supporting all 5 age groups,
    /// waypoint strolling, pollution reaction, and restoration celebration.
    /// </summary>
    public class CivilianNpcController : MonoBehaviour
    {
        [SerializeField] private NpcAgeGroup ageGroup = NpcAgeGroup.YoungAdult;
        [SerializeField] private bool isFemale;
        [SerializeField] private float walkSpeed = 1.35f;
        [SerializeField] private float roamRadius = 5.5f;

        private NpcActivityState _state = NpcActivityState.Walking;
        private Vector3 _homePos;
        private Vector3 _targetPos;
        private float _stateTimer;
        private ProceduralCharacterMotion _motion;

        public NpcAgeGroup AgeGroup => ageGroup;
        public bool IsFemale => isFemale;

        private void OnEnable()
        {
            GameEvents.OnRestorationUpdated += HandleRestorationUpdated;
        }

        private void OnDisable()
        {
            GameEvents.OnRestorationUpdated -= HandleRestorationUpdated;
        }

        private void Awake()
        {
            _homePos = transform.position;
            _motion = GetComponent<ProceduralCharacterMotion>();
            PickNextState();
        }

        public void Configure(NpcAgeGroup group, bool female)
        {
            ageGroup = group;
            isFemale = female;
            walkSpeed = group switch
            {
                NpcAgeGroup.Child => 1.85f,
                NpcAgeGroup.Teenager => 1.65f,
                NpcAgeGroup.Elderly => 0.90f,
                _ => 1.35f
            };
        }

        private void HandleRestorationUpdated(RestorationSnapshot snapshot)
        {
            if (snapshot.State == RestorationState.Restored)
            {
                _state = NpcActivityState.Celebrating;
                _stateTimer = 8f;
            }
            else if (snapshot.State == RestorationState.Polluted)
            {
                _state = NpcActivityState.ReactingToPollution;
                _stateTimer = 3f;
            }
        }

        private void Update()
        {
            _stateTimer -= Time.deltaTime;
            if (_stateTimer <= 0f)
                PickNextState();

            if (_state == NpcActivityState.Walking)
            {
                Vector3 delta = _targetPos - transform.position;
                delta.y = 0f;
                if (delta.sqrMagnitude < 0.2f)
                {
                    _state = NpcActivityState.Standing;
                    _stateTimer = Random.Range(2f, 4f);
                    _motion?.SetState(MotionState.Idle);
                }
                else
                {
                    Vector3 dir = delta.normalized;
                    transform.position += dir * (walkSpeed * Time.deltaTime);
                    transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(dir), Time.deltaTime * 6f);
                    _motion?.SetState(MotionState.Walk);
                }
            }
            else if (_state == NpcActivityState.Celebrating)
            {
                _motion?.SetState(MotionState.Walk);
                if (Random.value < 0.03f) _motion?.TriggerAttackPulse();
            }
            else
            {
                _motion?.SetState(MotionState.Idle);
            }
        }

        private void PickNextState()
        {
            int roll = Random.Range(0, 4);
            if (roll <= 1)
            {
                _state = NpcActivityState.Walking;
                Vector2 r = Random.insideUnitCircle * roamRadius;
                _targetPos = _homePos + new Vector3(r.x, 0f, r.y);
                _stateTimer = Random.Range(4f, 7f);
            }
            else
            {
                _state = roll == 2 ? NpcActivityState.Talking : NpcActivityState.Standing;
                _stateTimer = Random.Range(2.5f, 5f);
            }
        }
    }
}
