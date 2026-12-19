//---------------------------------------------------------------------------------------
//  WOTC Strategy Export - read-only strategy info exporter.
//
//  Also holds the session state that must survive map changes.
//  A map change is a load, or tactical <-> strategy.
//  The state lives on the class defaults. Only the static functions below write it.
//  Runtime writes to default.X compile only for config variables, so these are config
//  variables. Nothing ever calls SaveConfig, so they never reach an ini file.
//  Only ints and strings are kept here: never an Actor, a screen or a game state.
//---------------------------------------------------------------------------------------
class X2DownloadableContentInfo_WOTCStrategyExport extends X2DownloadableContentInfo;

var config int LastSeq;             // last seq handed out; BEGIN and PHASE share it
var config int LoadNum;             // times this process entered strategy (0 = no hook yet)
var config string LoadKind;         // how the current load entered strategy
var config int ExportCount;         // BEGIN blocks written in this process
var config int LastExportLoad;      // LoadNum of the last BEGIN
var config string LastExportCampaign;

// Automatic-export dedup. Console exports neither check nor update these.
var config int AutoExportCount;
var config int LastAutoLoad;
var config int LastAutoHistory;

// Per campaign: game time and history of its last BEGIN.
// The arrays are parallel: index i in each array is the same campaign.
// Each campaign is keyed by its StartTime.
var config array<string> CampaignIds;
var config array<int> CampaignDays;      // YYYYMMDD
var config array<int> CampaignSeconds;   // seconds into that day
var config array<int> CampaignHistories;

static event OnLoadedSavedGame()
{}

static event OnLoadedSavedGameToStrategy()
{
	BeginLoad("save");
}

static event OnPostMission()
{
	// When the tutorial is skipped, a new campaign plays its first mission before the first
	// strategy screen. The return from that mission still belongs to the new_campaign load.
	if (default.LoadKind == "new_campaign" && default.LastExportLoad != default.LoadNum)
		return;

	BeginLoad("from_tactical");
}

static event InstallNewCampaign(XComGameState StartState)
{
	// Only a strategy start state is a new campaign. The profile defaults set up at every
	// game start call this hook with a tactical start state. TLE ladders do too.
	// The profile defaults are set up in XComOnlineProfileSettings.ExtendedLaunch_InitToDefaults.
	if (StartState == none || XComGameStateContext_StrategyGameRule(StartState.GetContext()) == none)
		return;

	BeginLoad("new_campaign");
}

static function BeginLoad(string Kind)
{
	default.LoadNum = default.LoadNum + 1;
	default.LoadKind = Kind;
}

static function int GetLoadNum()
{
	return default.LoadNum;
}

static function string GetLoadKind()
{
	return default.LoadNum == 0 ? "unknown" : default.LoadKind;
}

static function int NextSeq()
{
	default.LastSeq = default.LastSeq + 1;
	return default.LastSeq;
}

static function bool IsUnchangedSinceAutoExport(int HistoryIndex)
{
	return default.AutoExportCount > 0 && default.LastAutoLoad == default.LoadNum && default.LastAutoHistory == HistoryIndex;
}

static function RecordAutoExport(int HistoryIndex)
{
	default.AutoExportCount = default.AutoExportCount + 1;
	default.LastAutoLoad = default.LoadNum;
	default.LastAutoHistory = HistoryIndex;
}

// Compares this BEGIN with earlier ones, then records it. Called once per BEGIN.
// The comparison uses the previous BEGIN of this process and of this campaign.
// Rewind = earlier game time, or the same time with a smaller history index.
static function RecordExport(string Campaign, int Day, int Seconds, int HistoryIndex, out int Rewind, out int CampaignChanged)
{
	local int i;

	Rewind = 0;
	CampaignChanged = 0;
	if (default.ExportCount > 0 && Campaign != default.LastExportCampaign)
		CampaignChanged = 1;

	i = default.CampaignIds.Find(Campaign);
	if (i == INDEX_NONE)
	{
		default.CampaignIds.AddItem(Campaign);
		default.CampaignDays.AddItem(Day);
		default.CampaignSeconds.AddItem(Seconds);
		default.CampaignHistories.AddItem(HistoryIndex);
	}
	else
	{
		if (Day < default.CampaignDays[i])
			Rewind = 1;
		else if (Day == default.CampaignDays[i] && Seconds < default.CampaignSeconds[i])
			Rewind = 1;
		else if (Day == default.CampaignDays[i] && Seconds == default.CampaignSeconds[i] && HistoryIndex < default.CampaignHistories[i])
			Rewind = 1;

		default.CampaignDays[i] = Day;
		default.CampaignSeconds[i] = Seconds;
		default.CampaignHistories[i] = HistoryIndex;
	}

	default.ExportCount = default.ExportCount + 1;
	default.LastExportLoad = default.LoadNum;
	default.LastExportCampaign = Campaign;
}

// Console command: XSEExport. It needs the game started with -allowconsole.
exec function XSEExport()
{
	class'XSE_Exporter'.static.Run("console");
}
