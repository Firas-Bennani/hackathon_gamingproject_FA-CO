namespace ReLoopTN.Contracts
{
    public enum RestorationState
    {
        Polluted = 0,
        Recovering = 1,
        Restored = 2
    }

    public enum PlayerRank
    {
        Apprentice = 0,
        Sorter = 1,
        Inventor = 2,
        GuardianOfTheMedina = 3
    }

    public enum HeatLevel
    {
        Normal = 0,
        Warm = 1,
        Dangerous = 2,
        Extreme = 3
    }

    public enum CitizenCharacterId
    {
        FemaleCitizen = 0,
        MaleCitizen = 1
    }

    public enum HandoverOption
    {
        BarbechaPickup = 0,
        MicroPointDrop = 1
    }
}
