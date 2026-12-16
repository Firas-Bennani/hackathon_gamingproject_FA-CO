using ReLoopTN.Contracts;
using UnityEngine;

namespace ReLoopTN.Player
{
    /// <summary>
    /// Handles choosing between FemaleCitizen and MaleCitizen, spawning the active player
    /// into the scene, and rebinding the 3rd-person camera & mobile controls.
    /// </summary>
    public class CharacterSelectionManager : MonoBehaviour
    {
        [SerializeField] private GameObject femaleCitizenPrefab;
        [SerializeField] private GameObject maleCitizenPrefab;
        [SerializeField] private Transform spawnPoint;
        [SerializeField] private ThirdPersonCameraController cameraController;
        [SerializeField] private CitizenCharacterId defaultSelection = CitizenCharacterId.MaleCitizen;
        [SerializeField] private bool spawnOnStart = true;

        private GameObject _activePlayer;
        private CitizenCharacterId _currentId;

        public GameObject ActivePlayer => _activePlayer;
        public CitizenCharacterId CurrentCharacterId => _currentId;

        private void Start()
        {
            if (cameraController == null && Camera.main != null)
            {
                cameraController = Camera.main.GetComponent<ThirdPersonCameraController>();
                if (cameraController == null)
                    cameraController = Camera.main.gameObject.AddComponent<ThirdPersonCameraController>();
            }

            if (spawnOnStart && _activePlayer == null)
                SelectAndSpawn(defaultSelection);
        }

        public void ConfigurePrefabs(GameObject femalePrefab, GameObject malePrefab, Transform spawn, ThirdPersonCameraController camCtrl)
        {
            femaleCitizenPrefab = femalePrefab;
            maleCitizenPrefab = malePrefab;
            spawnPoint = spawn;
            cameraController = camCtrl;
        }

        public void SelectAndSpawn(CitizenCharacterId characterId)
        {
            _currentId = characterId;
            Vector3 pos = spawnPoint != null ? spawnPoint.position : new Vector3(0f, 0.05f, 2.2f);
            Quaternion rot = spawnPoint != null ? spawnPoint.rotation : Quaternion.identity;

            if (_activePlayer != null)
            {
                pos = _activePlayer.transform.position;
                rot = _activePlayer.transform.rotation;
                Destroy(_activePlayer);
            }

            GameObject prefab = characterId == CitizenCharacterId.FemaleCitizen ? femaleCitizenPrefab : maleCitizenPrefab;
            if (prefab == null)
                return;

            _activePlayer = Instantiate(prefab, pos, rot);
            _activePlayer.name = characterId == CitizenCharacterId.FemaleCitizen ? "Player_FemaleCitizen" : "Player_MaleCitizen";

            var ctrl = _activePlayer.GetComponent<CitizenPlayerController>();
            if (ctrl == null) ctrl = _activePlayer.AddComponent<CitizenPlayerController>();
            if (cameraController != null)
            {
                ctrl.SetCameraTransform(cameraController.transform);
                cameraController.SetTarget(_activePlayer.transform);
            }

            if (_activePlayer.GetComponent<PlayerInteractionDetector>() == null)
                _activePlayer.AddComponent<PlayerInteractionDetector>();

            GameEvents.RaiseCitizenSelected(characterId);
        }
    }
}
