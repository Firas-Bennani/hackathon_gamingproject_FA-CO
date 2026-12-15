using System;

namespace ReLoopTN.Shared
{
    public enum UserProfileType
    {
        Citizen,
        WorkerBarbecha,
        PartnerCollaborator
    }

    public enum WorkerGender
    {
        Male,
        Female
    }

    [Serializable]
    public struct RealWorldProof
    {
        public string PhotoId;
        public float Latitude;
        public float Longitude;
        public WasteType WasteCategory;
        public bool IsValidated;
    }

    /// <summary>
    /// Modular contract for real-world camera photo & GPS validation (mocked locally until backend/YOLO integration).
    /// </summary>
    public interface IRealWorldValidationService
    {
        RealWorldProof CaptureMockPhotoAndGps(WasteType requestedCategory);
        void SubmitProofToPlatform(RealWorldProof proof, Action<bool> onResult);
    }
}
