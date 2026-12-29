//---------------------------------------------------------------------------------------
//  XSE_Exporter
//  Read-only dump of strategy-layer info into Launch.log.
//
//  Rules:
//   - Never creates or submits game states.
//   - Never calls functions that cache or roll data.
//   - May also export data the UI does not show. FORMAT.md marks such fields.
//
//  Line format (after the "XSE: " log tag):
//     <RECORD>|key=value|key=value...
//  Display strings are escaped by Esc. HTML tags are stripped first.
//   - '\' -> \\ and newline -> \n.
//   - Carriage returns are dropped.
//   - '|', '=', control characters and anything above '~' -> \uXXXX.
//     Example: '|' -> \u007C.
//---------------------------------------------------------------------------------------
class XSE_Exporter extends Object;

const XSE_FORMAT_VERSION = 14;
// Chosen hunt stage once the stronghold is available. UIChosenInfo.RefreshDisplay shows the faction
// influence (0 to eFactionInfluence_MAX - 1) as fragments, and this literal 3 when
// IsStrongholdMissionAvailable(). The game has no config for it; CHOSEN.hunt_stage and RULES.hunt_steps
// both use this one value.
const XSE_HUNT_STAGE_STRONGHOLD = 3;

var int LineCount;
var int Seq;

// Soldiers of this export and their bondmates, in the same order. Used by S_COHESION.
// A bondmate of 0 means no bond.
var array<int> BondSoldierIDs;
var array<int> BondMateIDs;

// One psi ability offered on UIChoosePsiAbility, sorted like the screen sorts them (SortPsiOffers).
struct XSE_PsiOffer
{
	var int iRank;
	var int iBranch;
	var string Fields;
};

//---------------------------------------------------------------------------------------
// Entry point
//---------------------------------------------------------------------------------------
// Returns true when a BEGIN ... END block was written, false for SKIP reason=not_in_strategy
// or reason=in_flight.
static function bool Run(string Trigger)
{
	local XSE_Exporter Exporter;

	Exporter = new class'XSE_Exporter';
	return Exporter.DoExport(Trigger);
}

// Returns true while the Avenger or the Skyranger flies and the projects are paused for it.
// OnTakeOff calls PauseProjectsForFlight, which sets their completion year to 9999 but keeps the
// work rate, so every remaining time reads as millions of days. ResumeProjectsPostFlight undoes it
// in the same call that ends flight mode. Flight mode alone is not enough: the map also uses it for
// camera pans, such as doom changes and faction reveals, which pause nothing.
static function bool IsPausedForFlight()
{
	local XComGameStateHistory History;
	local XComGameState_HeadquartersXCom XComHQ;
	local XComGameState_HeadquartersProject Proj;
	local StateObjectReference Ref;

	if (`HQPRES == none || `HQPRES.StrategyMap2D == none || !`HQPRES.StrategyMap2D.IsInFlightMode())
		return false;

	History = `XCOMHISTORY;
	XComHQ = XComGameState_HeadquartersXCom(History.GetSingleGameStateObjectForClass(class'XComGameState_HeadquartersXCom', true));
	if (XComHQ == none)
		return false;

	foreach XComHQ.Projects(Ref)
	{
		Proj = XComGameState_HeadquartersProject(History.GetGameStateForObjectID(Ref.ObjectID));
		if (Proj != none && !Proj.bProgressesDuringFlight && Proj.MakingProgress() && Proj.CompletionDateTime.m_iYear == 9999)
			return true;
	}
	return false;
}

function bool DoExport(string Trigger)
{
	local XComGameState_HeadquartersXCom XComHQ;
	local XComGameState_CampaignSettings Settings;
	local UIScreen Screen;
	local TDateTime GameTime;
	local string Campaign, S;
	local int HistoryIndex, Day, Seconds, Rewind, CampaignChanged, SelectedMission;

	XComHQ = XComGameState_HeadquartersXCom(`XCOMHISTORY.GetSingleGameStateObjectForClass(class'XComGameState_HeadquartersXCom', true));
	if (`HQPRES == none || XComHQ == none)
	{
		`log("XSE|SKIP|trigger=" $ Trigger $ "|reason=not_in_strategy",, 'XSE');
		return false;
	}
	if (IsPausedForFlight())
	{
		`log("XSE|SKIP|trigger=" $ Trigger $ "|reason=in_flight",, 'XSE');
		return false;
	}

	Settings = GetCampaignSettings();
	if (Settings != none)
		Campaign = Settings.StartTime;
	HistoryIndex = `XCOMHISTORY.GetCurrentHistoryIndex();
	if (GetGameTime(GameTime))
	{
		Day = GameTime.m_iYear * 10000 + GameTime.m_iMonth * 100 + GameTime.m_iDay;
		Seconds = int(GameTime.m_fTime);
	}
	class'X2DownloadableContentInfo_WOTCStrategyExport'.static.RecordExport(Campaign, Day, Seconds, HistoryIndex, Rewind, CampaignChanged);

	Seq = class'X2DownloadableContentInfo_WOTCStrategyExport'.static.NextSeq();
	LineCount = 0;

	// The screen is only held in a local variable. Only its class and fields are read.
	Screen = `HQPRES.ScreenStack.GetCurrentScreen();
	S = "BEGIN|v=" $ XSE_FORMAT_VERSION $ "|seq=" $ Seq $ "|trigger=" $ Trigger $ "|screen=" $ ScreenClassName(Screen)
		$ "|date=" $ GetGameDateString() $ "|history=" $ HistoryIndex
		$ "|realtime=" $ int(class'WorldInfo'.static.GetWorldInfo().RealTimeSeconds)
		$ "|load=" $ class'X2DownloadableContentInfo_WOTCStrategyExport'.static.GetLoadNum()
		$ "|load_kind=" $ class'X2DownloadableContentInfo_WOTCStrategyExport'.static.GetLoadKind()
		$ "|rewind=" $ Rewind $ "|campaign_changed=" $ CampaignChanged;
	SelectedMission = GetSelectedMissionID(XComHQ, Screen);
	if (SelectedMission != 0)
		S $= "|selected_mission=" $ SelectedMission;
	Emit(S);

	ExportCampaign(Settings);

	// Encoding self-test: one display string raw, without escaping, and the same string escaped.
	EmitEncodingTest();

	ExportResources(XComHQ);
	ExportInventory(XComHQ);
	ExportSoldiers(XComHQ);
	ExportStaff(XComHQ);
	ExportMissions(XComHQ);
	ExportResearch(XComHQ);
	ExportProvingGround(XComHQ);
	ExportBuildItems(XComHQ);
	ExportFacilities(XComHQ);
	ExportGTS(XComHQ);
	ExportResistance(XComHQ);
	ExportCovertActions(XComHQ);
	ExportThreats(XComHQ);
	ExportEvents(XComHQ);
	ExportRecruits(XComHQ);
	ExportScanSites(XComHQ);
	ExportBlackMarket(XComHQ);
	class'XSE_ProjectExport'.static.Export(self, XComHQ);

	Emit("END|seq=" $ Seq $ "|lines=" $ (LineCount + 1));
	return true;
}

// Writes one line when a tactical map starts, at UITacticalHUD OnInit. Not a full export.
// There is no strategy ruleset in tactical. So the date comes from the GameTime state
// that was copied into the tactical start state.
static function RunPhase(string Phase)
{
	local XComGameState_CampaignSettings Settings;
	local XComGameState_BattleData BattleData;
	local string S;

	S = "PHASE|phase=" $ Phase $ "|seq=" $ class'X2DownloadableContentInfo_WOTCStrategyExport'.static.NextSeq();
	Settings = GetCampaignSettings();
	S $= "|campaign=" $ (Settings != none ? Esc(Settings.StartTime) : "");
	S $= "|date=" $ GetGameDateString();

	BattleData = XComGameState_BattleData(`XCOMHISTORY.GetSingleGameStateObjectForClass(class'XComGameState_BattleData', true));
	if (BattleData != none)
		S $= "|mission=" $ Esc(BattleData.m_strOpName) $ "|mission_id=" $ BattleData.m_iMissionID;

	`log("XSE|" $ S,, 'XSE');
}

//---------------------------------------------------------------------------------------
// Campaign settings: everything chosen when the campaign started.
// Only fields are read, plus the four difficulty macros.
// The game itself uses those macros everywhere.
// DLC lists are template names only. DLC display names need the native GetDLCFriendlyName.
// The side effects of GetDLCFriendlyName are unknown.
//---------------------------------------------------------------------------------------
function ExportCampaign(XComGameState_CampaignSettings Settings)
{
	local int Difficulty, i, WaveIndex;
	local string S, DifficultyName, Waves, WaveNames;

	if (Settings == none)
	{
		Emit("CAMPAIGN|campaign=|status=missing");
		return;
	}

	Difficulty = `CampaignDifficultySetting;
	if (Difficulty >= 0 && Difficulty < class'UIShellDifficulty'.default.m_arrDifficultyTypeStrings.Length)
		DifficultyName = class'UIShellDifficulty'.default.m_arrDifficultyTypeStrings[Difficulty];
	S = "CAMPAIGN|campaign=" $ Esc(Settings.StartTime);
	S $= "|difficulty=" $ Esc(DifficultyName);
	S $= "|difficulty_n=" $ Difficulty;
	S $= "|tactical_difficulty_n=" $ `TacticalDifficultySetting;
	S $= "|strategy_difficulty_n=" $ `StrategyDifficultySetting;
	S $= "|game_length_n=" $ `GameLengthSetting;
	S $= "|ironman=" $ (Settings.bIronmanEnabled ? "1" : "0");
	S $= "|tutorial=" $ (Settings.bTutorialEnabled ? "1" : "0");
	S $= "|xpack_narrative=" $ (Settings.bXPackNarrativeEnabled ? "1" : "0");
	S $= "|integrated_dlc=" $ (Settings.bIntegratedDLCEnabled ? "1" : "0");

	// Second wave display names sit at the same index as their ID in UIShellDifficulty's
	// config list. An ID missing there keeps its slot as an empty name.
	for (i = 0; i < Settings.SecondWaveOptions.Length; i++)
	{
		WaveIndex = class'UIShellDifficulty'.default.SecondWaveOptions.Find('ID', Settings.SecondWaveOptions[i]);
		Waves $= (i == 0 ? "" : ",");
		if (WaveIndex != INDEX_NONE && WaveIndex < class'UIShellDifficulty'.default.SecondWaveDescriptions.Length)
			Waves $= Esc(class'UIShellDifficulty'.default.SecondWaveDescriptions[WaveIndex]);
		WaveNames $= (i == 0 ? "" : ",") $ Settings.SecondWaveOptions[i];
	}
	S $= "|second_wave=" $ Waves $ "|second_wave_t=" $ WaveNames;
	S $= "|narrative_dlc_t=" $ JoinNames(Settings.EnabledOptionalNarrativeDLC);
	S $= "|required_dlc_t=" $ JoinNames(Settings.RequiredDLC);
	Emit(S);
}

static function string JoinNames(array<name> Names)
{
	local int i;
	local string Out;

	for (i = 0; i < Names.Length; i++)
		Out $= (i == 0 ? "" : ",") $ Names[i];
	return Out;
}

static function XComGameState_CampaignSettings GetCampaignSettings()
{
	return XComGameState_CampaignSettings(`XCOMHISTORY.GetSingleGameStateObjectForClass(class'XComGameState_CampaignSettings', true));
}

// Returns the ID of the mission the player is looking at right now.
// On a mission screen on top of the stack, the mission is the screen's own MissionRef.
// GOps changes the screen's MissionRef as the player switches.
// On squad select, the mission is XComHQ.MissionRef, set just before squad select opens.
// XComHQ.MissionRef is not used anywhere else, because it keeps pointing at the last mission
// through the after-action screens.
static function int GetSelectedMissionID(XComGameState_HeadquartersXCom XComHQ, UIScreen Screen)
{
	local UIMission MissionScreen;

	MissionScreen = UIMission(Screen);
	if (MissionScreen != none)
		return MissionScreen.MissionRef.ObjectID;
	if (UISquadSelect(Screen) != none)
		return XComHQ.MissionRef.ObjectID;
	return 0;
}

// Class name of a screen without its package, e.g. UIChooseResearch; "" for none.
static function string ScreenClassName(UIScreen Screen)
{
	if (Screen == none)
		return "";
	return string(Screen.Class.Name);
}

//---------------------------------------------------------------------------------------
// Research
//
// Mirrors UIChooseResearch, but never calls XComHQ.GetAvailableTechsForResearch().
// When the tech tree is exhausted, GetAvailableTechsForResearch() rolls a random
// breakthrough and submits a game state. We repeat its filter without that branch.
// Hours are estimated without XComHQ.GetResearchHours(), which builds a scratch
// game state. See EstimateTechHours().
//---------------------------------------------------------------------------------------
function ExportResearch(XComGameState_HeadquartersXCom XComHQ)
{
	local XComGameStateHistory History;
	local XComGameState_Tech Tech, CurTech;
	local array<XComGameState_Tech> Normal, Shadow, Done;
	local array<StateObjectReference> DoneRefs, Breakthroughs;
	local StateObjectReference Ref;
	local XComGameState_HeadquartersProjectResearch Proj;
	local bool bHasShadowChamber, bExhausted;
	local int Hours;
	local string S;

	History = `XCOMHISTORY;
	bHasShadowChamber = (XComHQ.GetFacilityByName('ShadowChamber') != none);

	// Same filter as GetAvailableTechsForResearch(false) / (true), minus the breakthrough roll.
	CurTech = XComHQ.GetCurrentResearchTech();
	foreach History.IterateByClassType(class'XComGameState_Tech', Tech)
	{
		if (Tech.GetMyTemplate() == none)
			continue;
		if ((CurTech == none || Tech.ObjectID != CurTech.ObjectID) && XComHQ.IsTechAvailableForResearch(Tech.GetReference(), false))
			Normal.AddItem(Tech);
	}
	if (XComHQ.CurrentBreakthroughTech.ObjectID != 0)
	{
		if ((CurTech == none || XComHQ.CurrentBreakthroughTech.ObjectID != CurTech.ObjectID)
			&& XComHQ.IsTechAvailableForResearch(XComHQ.CurrentBreakthroughTech, false, false, true))
		{
			Normal.AddItem(XComGameState_Tech(History.GetGameStateForObjectID(XComHQ.CurrentBreakthroughTech.ObjectID)));
		}
	}
	else if (Normal.Length == 0)
	{
		// The game rolls a breakthrough tech the next time the list is built, if there is one
		// to roll. GetAvailableBreakthroughTechs only reads. It makes the same filter calls as above.
		Breakthroughs = XComHQ.GetAvailableBreakthroughTechs(true);
		bExhausted = Breakthroughs.Length > 0;
	}

	if (bHasShadowChamber)
	{
		CurTech = XComHQ.GetCurrentShadowTech();
		foreach History.IterateByClassType(class'XComGameState_Tech', Tech)
		{
			if (Tech.GetMyTemplate() == none)
				continue;
			if ((!XComHQ.HasActiveShadowProject() || CurTech == none || Tech.ObjectID != CurTech.ObjectID)
				&& XComHQ.IsTechAvailableForResearch(Tech.GetReference(), true))
				Shadow.AddItem(Tech);
		}
	}

	DoneRefs = XComHQ.GetCompletedResearchTechs();
	foreach DoneRefs(Ref)
	{
		Tech = XComGameState_Tech(History.GetGameStateForObjectID(Ref.ObjectID));
		if (Tech != none && Tech.GetMyTemplate() != none)
			Done.AddItem(Tech);
	}

	Emit("SECTION|name=research|count=" $ (Normal.Length + Shadow.Length + Done.Length));

	S = "RESEARCH|science=" $ XComHQ.GetScienceScore(true);
	S $= "|shadow_chamber=" $ (bHasShadowChamber ? "1" : "0");
	if (bExhausted)
		S $= "|tree_exhausted=1";
	Emit(S);

	// Research projects in progress or paused, in the labs and the Shadow Chamber.
	// Proving Ground is separate.
	foreach XComHQ.Projects(Ref)
	{
		Proj = XComGameState_HeadquartersProjectResearch(History.GetGameStateForObjectID(Ref.ObjectID));
		if (Proj == none || Proj.bProvingGroundProject)
			continue;
		Tech = XComGameState_Tech(History.GetGameStateForObjectID(Proj.ProjectFocus.ObjectID));
		if (Tech == none || Tech.GetMyTemplate() == none)
			continue;

		// The UI shows exact hours for the active project, a projection for paused ones.
		Hours = Proj.bForcePaused ? Proj.GetProjectedNumHoursRemaining() : Proj.GetCurrentNumHoursRemaining();

		S = "R_PROJECT|list=" $ (Proj.bShadowProject ? "shadow" : "labs");
		S $= "|tech=" $ Esc(Tech.GetDisplayName());
		S $= "|tech_t=" $ Tech.GetMyTemplateName();
		S $= "|paused=" $ (Proj.bForcePaused ? "1" : "0");
		S $= HoursFields(Hours, Proj.bInstant);
		S $= "|pct=" $ int(100 * Proj.GetPercentComplete());
		S $= TechFlags(Tech);
		Emit(S);
	}

	foreach Normal(Tech)
		ExportTechChoice(XComHQ, Tech, "labs", XComHQ.ResearchCostScalars, 0, Normal.Length > 0);
	foreach Shadow(Tech)
		ExportTechChoice(XComHQ, Tech, "shadow", XComHQ.ResearchCostScalars, 0, Normal.Length > 0);

	// Completed research (the Research Archives list)
	foreach Done(Tech)
	{
		Emit("R_DONE|tech=" $ Esc(Tech.GetDisplayName()) $ "|tech_t=" $ Tech.GetMyTemplateName()
			$ (Tech.TimesResearched > 1 ? "|times=" $ Tech.TimesResearched : ""));
	}
}

// Writes one entry of a research or Proving Ground choice list.
// The screens are UIChooseResearch and UIChooseProject.
function ExportTechChoice(XComGameState_HeadquartersXCom XComHQ, XComGameState_Tech Tech, string ListName,
	array<StrategyCostScalar> CostScalars, int DiscountPercent, bool bNormalTechsAvailable)
{
	local X2TechTemplate T;
	local StrategyRequirement Req;
	local StrategyCost EmptyCost;
	local bool bPaused, bFree;
	local string S, Summary;
	local int Hours;

	T = Tech.GetMyTemplate();
	bPaused = XComHQ.HasPausedProject(Tech.GetReference());
	// The UI shows no cost for paused projects and for completed non-repeatable techs.
	bFree = bPaused || (XComHQ.TechIsResearched(Tech.GetReference()) && !T.bRepeatable);
	Req = GetBestRequirementsForUI(XComHQ, T);

	Hours = EstimateTechHours(XComHQ, Tech, bNormalTechsAvailable);

	Summary = Tech.GetSummary();
	if (T.GetValueFn != none)
		Summary = Repl(Summary, "%VALUE", T.GetValueFn());

	S = (ListName == "proving_ground" ? "PG_AVAIL" : "R_AVAIL");
	S $= "|list=" $ ListName;
	S $= "|tech=" $ Esc(Tech.GetDisplayName());
	S $= "|tech_t=" $ Tech.GetMyTemplateName();
	S $= HoursFields(Hours, Hours == 0);
	if (bFree)
	{
		S $= CostFields(XComHQ, EmptyCost, CostScalars, 0);
		S $= "|can_start=1";
	}
	else
	{
		S $= CostFields(XComHQ, T.Cost, CostScalars, DiscountPercent);
		S $= "|can_start=" $ (XComHQ.MeetsRequirmentsAndCanAffordCost(T.Requirements, T.Cost, CostScalars, DiscountPercent, T.AlternateRequirements) ? "1" : "0");
		S $= "|meets_req=" $ (XComHQ.MeetsAllStrategyRequirements(Req) ? "1" : "0");
		S $= "|req=" $ Esc(class'UIUtilities_Strategy'.static.GetTechReqString(Req, T.Cost));
	}
	S $= "|paused=" $ (bPaused ? "1" : "0");
	S $= "|priority=" $ (Tech.IsPriority() ? "1" : "0");
	S $= "|tier=" $ T.SortingTier;
	S $= TechFlags(Tech);
	S $= "|summary=" $ Esc(Summary);
	Emit(S);
}

// UIChooseResearch.GetBestStrategyRequirementsForUI
static function StrategyRequirement GetBestRequirementsForUI(XComGameState_HeadquartersXCom XComHQ, X2TechTemplate T)
{
	local StrategyRequirement AltRequirement;

	if (!XComHQ.MeetsAllStrategyRequirements(T.Requirements) && T.AlternateRequirements.Length > 0)
	{
		foreach T.AlternateRequirements(AltRequirement)
		{
			if (XComHQ.MeetsAllStrategyRequirements(AltRequirement))
				return AltRequirement;
		}
	}
	return T.Requirements;
}

static function string TechFlags(XComGameState_Tech Tech)
{
	local string S;

	if (Tech.IsInstant())
		S $= "|instant=1";
	if (Tech.bBreakthrough)
		S $= "|breakthrough=1";
	if (Tech.bInspired)
		S $= "|inspired=1";
	if (Tech.GetMyTemplate().bRepeatable)
		S $= "|repeatable=1";
	if (Tech.GetMyTemplate().bAutopsy)
		S $= "|autopsy=1";
	return S;
}

//---------------------------------------------------------------------------------------
// Research time estimate, read-only.
// Returns 0 for instant.
// Returns -1 if no progress is possible, i.e. no scientists / engineers.
// Returns -2 if unknown. See the breakthrough note below.
// Same result as XComHQ.GetResearchHours(). GetResearchHours() instead creates a scratch
// project in a pending game state. That game state is never submitted.
// Here the formula of XComGameState_HeadquartersProjectResearch / ...ProvingGround
// is repeated on plain values.
//---------------------------------------------------------------------------------------
function int EstimateTechHours(XComGameState_HeadquartersXCom XComHQ, XComGameState_Tech Tech, bool bNormalTechsAvailable)
{
	local XComGameState_HeadquartersProjectResearch Paused;
	local int Work, Points;

	Paused = XComHQ.GetPausedProject(Tech.GetReference());
	if (Paused != none)
		return Paused.bInstant ? 0 : Paused.GetProjectedNumHoursRemaining();

	if (Tech.IsInstant())
		return 0;

	// For a breakthrough tech, XComGameState_Tech.GetProjectPoints() calls
	// GetAvailableTechsForResearch(). When the tree is exhausted and no breakthrough is stored,
	// GetAvailableTechsForResearch() may roll and submit a game state.
	// Only call GetProjectPoints() when that cannot happen.
	if (Tech.bBreakthrough && XComHQ.CurrentBreakthroughTech.ObjectID == 0 && !bNormalTechsAvailable)
		return -2;

	Work = TechWorkPerHour(XComHQ, Tech, false);
	Points = Tech.GetProjectPoints(Work);
	if (Work > 0)
		return Points / Work;

	Work = TechWorkPerHour(XComHQ, Tech, true);
	if (Work > 0)
		return Points / Work;
	return -1;
}

// Mirrors CalculateWorkPerHour() of a new research project.
// "New" means not yet queued and not paused.
function int TechWorkPerHour(XComGameState_HeadquartersXCom XComHQ, XComGameState_Tech Tech, bool bAssumeActive)
{
	local XComGameState_HeadquartersResistance ResHQ;
	local X2TechTemplate T;
	local int Work;

	T = Tech.GetMyTemplate();

	if (T.bProvingGround)
	{
		// A new project is not at the front of the build queue.
		if (!bAssumeActive)
			return 0;
		Work = XComHQ.ProvingGroundRate;
		Work += Round(float(Work) * (float(XComHQ.EngineeringEffectivenessPercentIncrease) / 100.0));
		return Work;
	}

	if (T.bShadowProject)
		return XComHQ.GetScienceScore(true);

	if (XComHQ.HasActiveShadowProject() && !bAssumeActive)
		return 0;

	Work = Tech.bBreakthrough ? 5 : XComHQ.GetScienceScore(true);
	if (Work == 0)
		return 0;

	Work += Round(float(Work) * (float(XComHQ.ResearchEffectivenessPercentIncrease) / 100.0));

	ResHQ = XComGameState_HeadquartersResistance(`XCOMHISTORY.GetSingleGameStateObjectForClass(class'XComGameState_HeadquartersResistance', true));
	if (ResHQ != none)
	{
		if (Tech.IsWeaponTech() && ResHQ.WeaponsResearchScalar > 0)
			Work = Round(float(Work) * ResHQ.WeaponsResearchScalar);
		else if (Tech.IsArmorTech() && ResHQ.ArmorResearchScalar > 0)
			Work = Round(float(Work) * ResHQ.ArmorResearchScalar);
	}
	return Work;
}

//---------------------------------------------------------------------------------------
// Proving Ground: the UIFacility_ProvingGround build queue and the UIChooseProject list.
//---------------------------------------------------------------------------------------
function ExportProvingGround(XComGameState_HeadquartersXCom XComHQ)
{
	local XComGameStateHistory History;
	local XComGameState_FacilityXCom Facility;
	local XComGameState_HeadquartersProjectProvingGround Proj;
	local XComGameState_Tech Tech;
	local array<XComGameState_Tech> Avail;
	local array<StateObjectReference> AvailRefs;
	local StateObjectReference Ref;
	local int i, Hours, QueueLines;
	local string S;

	History = `XCOMHISTORY;
	Facility = XComHQ.GetFacilityByName('ProvingGround');
	if (Facility == none)
	{
		Emit("SECTION|name=proving_ground|count=0|status=no_facility");
		return;
	}

	// The count must match the PG_QUEUE / PG_AVAIL lines below, which skip missing states.
	for (i = 0; i < Facility.BuildQueue.Length; i++)
	{
		if (XComGameState_HeadquartersProjectProvingGround(History.GetGameStateForObjectID(Facility.BuildQueue[i].ObjectID)) != none)
			QueueLines++;
	}
	AvailRefs = XComHQ.GetAvailableProvingGroundProjects();   // read-only (no state changes)
	foreach AvailRefs(Ref)
	{
		Tech = XComGameState_Tech(History.GetGameStateForObjectID(Ref.ObjectID));
		if (Tech != none && Tech.GetMyTemplate() != none)
			Avail.AddItem(Tech);
	}

	Emit("SECTION|name=proving_ground|count=" $ (QueueLines + Avail.Length));
	Emit("PG|rate=" $ XComHQ.ProvingGroundRate $ "|discount_pct=" $ XComHQ.ProvingGroundPercentDiscount);

	// Queue: the first entry shows its exact remaining time.
	// Each later entry adds its projection to the running total.
	// UIFacility_ProvingGround.UpdateBuildQueue does the same.
	for (i = 0; i < Facility.BuildQueue.Length; i++)
	{
		Proj = XComGameState_HeadquartersProjectProvingGround(History.GetGameStateForObjectID(Facility.BuildQueue[i].ObjectID));
		if (Proj == none)
			continue;
		Tech = XComGameState_Tech(History.GetGameStateForObjectID(Proj.ProjectFocus.ObjectID));

		if (i == 0)
			Hours = Proj.GetCurrentNumHoursRemaining();
		else if (Hours >= 0)
			Hours += Proj.GetProjectedNumHoursRemaining();

		S = "PG_QUEUE|pos=" $ (i + 1);
		S $= "|tech=" $ Esc(Tech != none ? Tech.GetDisplayName() : "");
		S $= "|tech_t=" $ (Tech != none ? Tech.GetMyTemplateName() : '');
		S $= HoursFields(Hours, Proj.bInstant);
		if (i == 0)
			S $= "|pct=" $ int(100 * Proj.GetPercentComplete());
		Emit(S);
	}

	foreach Avail(Tech)
	{
		ExportTechChoice(XComHQ, Tech, "proving_ground", XComHQ.ProvingGroundCostScalars, XComHQ.ProvingGroundPercentDiscount, true);
	}
}

//---------------------------------------------------------------------------------------
// Engineering: Build Items (UIInventory_BuildItems)
//---------------------------------------------------------------------------------------
function ExportBuildItems(XComGameState_HeadquartersXCom XComHQ)
{
	local X2ItemTemplateManager ItemMgr;
	local array<X2ItemTemplate> Buildable, Shown;
	local X2ItemTemplate T;
	local XComGameState_HeadquartersProjectBuildItem BuildProj;
	local XComGameState_Item ItemState;
	local StateObjectReference Ref;
	local string S, Tab;
	local float EngBonus;
	local bool bTutorialLock, bCanBuild;

	ItemMgr = class'X2ItemTemplateManager'.static.GetItemTemplateManager();
	Buildable = ItemMgr.GetBuildableItemTemplates();   // read-only template filter

	foreach Buildable(T)
	{
		if (GetBuildTab(ItemMgr, T) != "")
			Shown.AddItem(T);
	}

	// UIInventory_BuildItems.InWelcomeToEngineering: during the tutorial only one item can be built.
	bTutorialLock = !class'XComGameState_HeadquartersXCom'.static.IsObjectiveCompleted(class'UIInventory_BuildItems'.default.WelcomeEngineeringObjective);

	Emit("SECTION|name=build_items|count=" $ Shown.Length);
	Emit("ENGINEERING|engineering=" $ XComHQ.GetEngineeringScore(true) $ (bTutorialLock ? "|tutorial_lock=1" : ""));

	// Item build projects in progress. They are rare in WOTC, because almost every item is instant.
	foreach XComHQ.Projects(Ref)
	{
		BuildProj = XComGameState_HeadquartersProjectBuildItem(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
		if (BuildProj == none)
			continue;
		ItemState = XComGameState_Item(`XCOMHISTORY.GetGameStateForObjectID(BuildProj.ProjectFocus.ObjectID));
		Emit("BUILD_QUEUE|item=" $ Esc(ItemState != none ? CleanItemName(ItemState.GetMyTemplate().GetItemFriendlyName()) : "")
			$ "|item_t=" $ (ItemState != none ? ItemState.GetMyTemplateName() : '')
			$ HoursFields(BuildProj.GetCurrentNumHoursRemaining(), BuildProj.bInstant));
	}

	foreach Shown(T)
	{
		Tab = GetBuildTab(ItemMgr, T);
		EngBonus = class'UIUtilities_Strategy'.static.GetEngineeringDiscount(T.Requirements.RequiredEngineeringScore);

		S = "BUILD|tab=" $ Tab;
		S $= "|item=" $ Esc(CleanItemName(T.GetItemFriendlyName()));
		S $= "|item_t=" $ T.DataName;
		S $= "|cat=" $ T.ItemCat;
		S $= "|tier=" $ T.Tier;
		S $= "|owned=" $ CountOwned(XComHQ, T.DataName);
		S $= HoursFields(EstimateItemBuildHours(XComHQ, T), T.GetPointsToComplete() == 0);
		S $= CostFields(XComHQ, T.Cost, XComHQ.ItemBuildCostScalars, EngBonus);
		if (EngBonus > 0)
			S $= "|eng_discount_pct=" $ int(EngBonus);
		// UIInventory_BuildItems.CanBuildItem
		bCanBuild = (!bTutorialLock || T.DataName == class'UIInventory_BuildItems'.default.TutorialBuildItem);
		bCanBuild = bCanBuild && XComHQ.MeetsRequirmentsAndCanAffordCost(T.Requirements, T.Cost, XComHQ.ItemBuildCostScalars, EngBonus, T.AlternateRequirements);
		S $= "|can_build=" $ (bCanBuild ? "1" : "0");
		S $= "|req=" $ Esc(class'UIUtilities_Strategy'.static.GetStrategyReqString(T.Requirements));
		if (T.bPriority)
			S $= "|priority=1";
		if (T.bOneTimeBuild)
			S $= "|one_time=1";
		Emit(S);
	}
}

// Returns the Build Items tab the template appears on.
// Returns "" when the template is not shown on that screen.
static function string GetBuildTab(X2ItemTemplateManager ItemMgr, X2ItemTemplate T)
{
	if (ItemMgr.BuildItemWeaponCategories.Find(T.ItemCat) != INDEX_NONE)
		return "weapon";
	if (ItemMgr.BuildItemArmorCategories.Find(T.ItemCat) != INDEX_NONE)
		return "armor";
	if (ItemMgr.BuildItemMiscCategories.Find(T.ItemCat) != INDEX_NONE)
		return "misc";
	return "";
}

// Returns the Quantity column of UIInventory_BuildItems.
// That is HQ storage plus everything equipped by crew.
static function int CountOwned(XComGameState_HeadquartersXCom XComHQ, name TemplateName)
{
	local XComGameStateHistory History;
	local XComGameState_Item Item;
	local XComGameState_Unit Unit;
	local StateObjectReference ItemRef, UnitRef;
	local int Qty;

	History = `XCOMHISTORY;
	foreach XComHQ.Inventory(ItemRef)
	{
		Item = XComGameState_Item(History.GetGameStateForObjectID(ItemRef.ObjectID));
		if (Item != none && Item.GetMyTemplateName() == TemplateName)
			Qty += Item.Quantity;
	}
	foreach XComHQ.Crew(UnitRef)
	{
		Unit = XComGameState_Unit(History.GetGameStateForObjectID(UnitRef.ObjectID));
		if (Unit == none)
			continue;
		foreach Unit.InventoryItems(ItemRef)
		{
			Item = XComGameState_Item(History.GetGameStateForObjectID(ItemRef.ObjectID));
			if (Item != none && Item.GetMyTemplateName() == TemplateName)
				Qty += Item.Quantity;
		}
	}
	return Qty;
}

// Same result as XComHQ.GetItemBuildTime(), without its scratch game state.
// Repeats XComGameState_HeadquartersProjectBuildItem.SetProjectFocus
// and CalculateWorkPerHour(assume active).
static function int EstimateItemBuildHours(XComGameState_HeadquartersXCom XComHQ, X2ItemTemplate T)
{
	local int Points, Work;

	if (T.GetPointsToComplete() == 0)
		return 0;

	Points = Round(float(T.GetPointsToComplete()) * `ScaleStrategyArrayFloat(class'X2StrategyGameRulesetDataStructures'.default.BuildItemProject_TimeScalar));
	Work = XComHQ.XComHeadquarters_DefaultConstructionWorkPerHour;
	Work += Round(float(Work) * (float(XComHQ.EngineeringEffectivenessPercentIncrease) / 100.0));
	return (Work > 0) ? (Points / Work) : -1;
}

//---------------------------------------------------------------------------------------
// Avenger facilities
//
// One ROOM line per room of the Avenger, in map order.
// Room states are the same as in UIFacilityGrid_FacilityOverlay.UpdateData.
// Several game helpers are avoided because they build scratch game states:
// Room.GetLootString, Room.GetEstimatedClearHours, XComHQ.GetFacilityBuildEstimateString.
// Their results are recomputed read-only.
// Room.GetUpgradeProject is avoided too. It reads a field of a project that may be none.
//---------------------------------------------------------------------------------------
function ExportFacilities(XComGameState_HeadquartersXCom XComHQ)
{
	local XComGameState_HeadquartersRoom Room;
	local array<XComGameState_HeadquartersRoom> Rooms;
	local XComGameState_GeoscapeEntity At;
	local string S;
	local int i;

	foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_HeadquartersRoom', Room)
	{
		for (i = 0; i < Rooms.Length; i++)
		{
			if (Room.MapIndex < Rooms[i].MapIndex)
				break;
		}
		Rooms.InsertItem(i, Room);
	}

	Emit("SECTION|name=facilities|count=" $ Rooms.Length);
	S = "AVENGER|construction_rate=" $ XComHQ.ConstructionRate
		$ "|power=" $ XComHQ.GetPowerConsumed() $ "/" $ XComHQ.GetPowerProduced()
		$ (XComHQ.bInstantSingleExcavation ? "|instant_excavation=1" : "");
	// Where the Avenger is parked or scanning: XComHQ.CurrentLocation
	At = XComGameState_GeoscapeEntity(`XCOMHISTORY.GetGameStateForObjectID(XComHQ.CurrentLocation.ObjectID));
	if (At != none)
		S $= "|at_id=" $ At.ObjectID $ "|at_kind=" $ SiteKind(At);
	Emit(S);

	foreach Rooms(Room)
		ExportRoom(XComHQ, Room);

	ExportBuildableFacilities(XComHQ);
}

function ExportRoom(XComGameState_HeadquartersXCom XComHQ, XComGameState_HeadquartersRoom Room)
{
	local XComGameState_FacilityXCom Facility;
	local X2FacilityTemplate FT;
	local X2SpecialRoomFeatureTemplate Feature;
	local XComGameState_HeadquartersProject Proj;
	local StrategyCost ClearCost;
	local string S, RoomState;
	local int Hours;
	local bool bMeetsReq;

	Facility = Room.GetFacility();
	// While a facility is being built, the facility is not on the room yet.
	// Instead, the facility is the focus of the room's BuildFacility project.
	// UIFacilityGrid_FacilityOverlay.GetFacility finds the facility the same way.
	if (Facility == none && Room.UnderConstruction)
	{
		Proj = FindRoomProject(XComHQ, Room, class'XComGameState_HeadquartersProjectBuildFacility');
		if (Proj != none)
			Facility = XComGameState_FacilityXCom(`XCOMHISTORY.GetGameStateForObjectID(Proj.ProjectFocus.ObjectID));
	}
	FT = (Facility != none) ? Facility.GetMyTemplate() : none;
	Feature = Room.GetSpecialFeature();

	// Same order of checks as UIFacilityGrid_FacilityOverlay.UpdateData
	if (Facility != none)
	{
		if (Facility.bTutorialLocked)        RoomState = "tutorial_locked";
		else if (Room.UnderConstruction)     RoomState = "under_construction";
		else if (FT != none && FT.bIsCoreFacility) RoomState = "core";
		else                                 RoomState = "facility";
	}
	else
	{
		if (Room.bTutorialLocked)            RoomState = "tutorial_locked";
		else if (Room.ClearingRoom)          RoomState = "clearing";
		else if (Room.Locked)                RoomState = "locked";
		else if (Feature != none && !Room.HasShieldedPowerCoil()) RoomState = "feature";
		else                                 RoomState = "empty";   // a cleared power coil room is shown as buildable
	}

	S = "ROOM|room_id=" $ Room.ObjectID $ "|map=" $ Room.MapIndex $ "|row=" $ Room.GridRow;
	// Grid rooms run left to right inside a row, as in UIFacilityGrid.InitializeNavigationGrid.
	// Core facilities have GridRow -1 and no column.
	if (Room.GridRow >= 0)
		S $= "|col=" $ ((Room.MapIndex - class'XComGameState_HeadquartersXCom'.default.XComHeadquarters_MinGridIndex)
			% class'XComGameState_HeadquartersXCom'.default.XComHeadquarters_RoomRowLength);
	S $= "|state=" $ RoomState;

	if (Facility != none)
	{
		S $= "|facility=" $ Esc(FT != none ? FT.DisplayName : "");
		S $= "|facility_t=" $ Facility.GetMyTemplateName();
		S $= "|power=" $ Facility.GetPowerOutput();
		if (Facility.UpkeepCost > 0 && !Room.UnderConstruction)   // the facility list shows no upkeep while building
			S $= "|upkeep=" $ Facility.UpkeepCost;
		if (RoomState == "core" || RoomState == "facility")
			S $= "|queue=" $ Esc(Facility.GetQueueMessage());
	}
	if (Room.HasShieldedPowerCoil())
		S $= "|power_coil=1";
	if (Feature != none && Facility == none)
	{
		S $= "|feature=" $ Esc(Room.GetSpecialFeatureLabel());
		S $= "|feature_t=" $ Room.SpecialFeature;
	}

	if (RoomState == "under_construction")
	{
		Proj = FindRoomProject(XComHQ, Room, class'XComGameState_HeadquartersProjectBuildFacility');
		S $= ProjectTimeFields(Proj);
	}
	else if (RoomState == "clearing")
	{
		Proj = Room.GetClearRoomProject();
		S $= ProjectTimeFields(Proj);
	}
	else if (RoomState == "feature")
	{
		// What build mode shows on hover: requirement, or cost and reward, as in UpdateFeatureRoom.
		// The excavation time estimate of UIRoom is added too.
		if (Feature.GetDepthBasedCostFn != none)
			ClearCost = Feature.GetDepthBasedCostFn(Room);
		else
			ClearCost = Feature.Cost;
		bMeetsReq = XComHQ.MeetsAllStrategyRequirements(Feature.Requirements);
		S $= "|clear=" $ Esc(Feature.ClearText);
		S $= CostFields(XComHQ, ClearCost, XComHQ.RoomSpecialFeatureCostScalars, 0);
		S $= "|meets_req=" $ (bMeetsReq ? "1" : "0");
		if (!bMeetsReq)
			S $= "|req=" $ Esc(class'UIUtilities_Strategy'.static.GetStrategyReqString(Feature.Requirements));
		else
			S $= RoomLootFields(Room);
		S $= "|build_slots=" $ Room.BuildSlots.Length;
		Hours = EstimateClearHours(XComHQ, Room, Feature);
		S $= "|clear_hours=" $ Hours;
		if (Hours > 0)
			S $= "|clear_days=" $ class'X2StrategyGameRulesetDataStructures'.static.HoursToDays(Hours);
	}
	Emit(S);

	// Staff: a facility's own slots, or the room's build slots for excavation or construction
	if (Facility != none && !Room.UnderConstruction)
		ExportStaffSlots(Room, Facility.StaffSlots, "facility", FT != none && FT.bHideStaffSlots);
	else if (Room.BuildSlots.Length > 0 && (Room.UnderConstruction || Room.ClearingRoom || RoomState == "feature"))
		ExportStaffSlots(Room, Room.BuildSlots, "build", false, Room.UnderConstruction ? 1 : 0);   // construction uses only the first slot, as in UIRoomStaffContainer

	if (Facility != none && (RoomState == "core" || RoomState == "facility"))
		ExportFacilityUpgrades(XComHQ, Room, Facility);

}

// Returns a project's remaining time the way the grid shows it.
// The time is exact while the project is progressing, and a projection when it is paused.
static function string ProjectTimeFields(XComGameState_HeadquartersProject Proj)
{
	local int Hours;

	if (Proj == none)
		return "|hours=-2";
	if (Proj.MakingProgress())
	{
		Hours = Proj.GetCurrentNumHoursRemaining();
		if (Hours <= 0)
			Hours = 1;   // same guard as the grid overlay
		return HoursFields(Hours, false);
	}
	return "|paused=1" $ HoursFields(Proj.GetProjectedNumHoursRemaining(), false);
}

// Returns the facility construction project of a room.
// In a BuildFacility project, AuxilaryReference is the room.
static function XComGameState_HeadquartersProject FindRoomProject(XComGameState_HeadquartersXCom XComHQ,
	XComGameState_HeadquartersRoom Room, class<XComGameState_HeadquartersProject> ProjClass)
{
	local StateObjectReference Ref;
	local XComGameState_HeadquartersProject Proj;

	foreach XComHQ.Projects(Ref)
	{
		Proj = XComGameState_HeadquartersProject(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
		if (Proj != none && ClassIsChildOf(Proj.Class, ProjClass) && Proj.AuxilaryReference.ObjectID == Room.ObjectID)
			return Proj;
	}
	return none;
}

// Returns "|loot=..|loot_t=Name:qty,.." from the room's pre-rolled loot.
// Unlike GetLootString, this function builds no scratch state.
static function string RoomLootFields(XComGameState_HeadquartersRoom Room)
{
	local X2ItemTemplateManager ItemMgr;
	local X2ItemTemplate T;
	local array<name> Names;
	local array<int> Counts;
	local name LootName;
	local string L, LT;
	local int i;

	if (Room.Loot.LootToBeCreated.Length == 0)
		return "";

	foreach Room.Loot.LootToBeCreated(LootName)
	{
		i = Names.Find(LootName);
		if (i == INDEX_NONE)
		{
			Names.AddItem(LootName);
			Counts.AddItem(1);
		}
		else
		{
			Counts[i] += 1;
		}
	}

	ItemMgr = class'X2ItemTemplateManager'.static.GetItemTemplateManager();
	for (i = 0; i < Names.Length; i++)
	{
		T = ItemMgr.FindItemTemplate(Names[i]);
		L $= (L == "" ? "" : ", ") $ (T != none ? T.GetItemFriendlyName() : string(Names[i])) $ " x" $ Counts[i];
		LT $= (LT == "" ? "" : ",") $ Names[i] $ ":" $ Counts[i];
	}
	return "|loot=" $ Esc(L) $ "|loot_t=" $ LT;
}

// Returns the same result as Room.GetEstimatedClearHours().
// It does what XComGameState_HeadquartersProjectClearRoom SetProjectFocus and
// GetProjectedNumHoursRemaining do, but on plain values.
static function int EstimateClearHours(XComGameState_HeadquartersXCom XComHQ, XComGameState_HeadquartersRoom Room, X2SpecialRoomFeatureTemplate Feature)
{
	local XComGameState_HeadquartersResistance ResHQ;
	local int Points, Rate, Slots, Work;

	Points = Feature.GetPointsToComplete() * Room.BuildSlots.Length;
	if (Room.GridRow == 0)
		Points *= `ScaleStrategyArrayFloat(class'X2StrategyGameRulesetDataStructures'.default.ClearRoomProjectFirstRow_TimeScalar);
	Points = Round(float(Points) * `ScaleStrategyArrayFloat(class'X2StrategyGameRulesetDataStructures'.default.ClearRoomProject_TimeScalar));

	Rate = XComHQ.ConstructionRate;
	if (Rate == 0)
		Rate = XComHQ.XComHeadquarters_DefaultConstructionWorkPerHour;
	Slots = Max(Room.GetNumFilledBuildSlots(), 1);

	ResHQ = XComGameState_HeadquartersResistance(`XCOMHISTORY.GetSingleGameStateObjectForClass(class'XComGameState_HeadquartersResistance', true));
	Work = Round(float(Rate * Slots) * (ResHQ != none ? ResHQ.GetExcavateScalar() : 1.0));
	return (Work > 0) ? (Points / Work) : -1;
}

function ExportStaffSlots(XComGameState_HeadquartersRoom Room, array<StateObjectReference> SlotRefs, string Kind, bool bFacilityHidesSlots, optional int MaxSlots)
{
	local XComGameState_StaffSlot Slot;
	local XComGameState_Unit Unit;
	local string S, SlotType;
	local int i;

	for (i = 0; i < SlotRefs.Length && (MaxSlots == 0 || i < MaxSlots); i++)
	{
		Slot = XComGameState_StaffSlot(`XCOMHISTORY.GetGameStateForObjectID(SlotRefs[i].ObjectID));
		if (Slot == none || Slot.GetMyTemplate() == none || Slot.IsHidden())
			continue;

		if (Slot.IsEngineerSlot())       SlotType = "engineer";
		else if (Slot.IsScientistSlot()) SlotType = "scientist";
		else if (Slot.IsSoldierSlot())   SlotType = "soldier";
		else                             SlotType = "other";

		S = "R_STAFF|room_id=" $ Room.ObjectID $ "|kind=" $ Kind $ "|slot=" $ i $ "|type=" $ SlotType;
		S $= "|slot_t=" $ Slot.GetMyTemplateName();
		if (bFacilityHidesSlots)
			S $= "|ui_hidden=1";
		if (Slot.IsLocked())
		{
			S $= "|locked=1";
		}
		else if (Slot.IsSlotFilled())
		{
			Unit = Slot.GetAssignedStaff();
			S $= "|unit=" $ Esc(Slot.GetNameDisplayString());
			S $= "|unit_id=" $ Slot.GetAssignedStaffRef().ObjectID;
			if (Slot.IsSlotFilledWithGhost())
				S $= "|ghost=1";
			if (Unit != none && !Unit.IsSoldier())
				S $= "|skill=" $ Unit.GetSkillLevel();
			S $= "|bonus=" $ Esc(Slot.GetBonusDisplayString());
		}
		else
		{
			S $= "|empty=1";
			S $= SlotCandidateFields(Slot);
		}
		Emit(S);
	}
}

// Returns "|candidates=..|ghosts=N": who the slot's drop-down list offers (UIPersonnel_DropDown
// uses GetValidUnitsForSlot). The default list checks ValidUnitForSlot for every crew member:
// can be staffed, right type, and can leave the current slot. The vanilla checks only read state.
// A pair (bond slot) is written as id+id. Ghosts are the Workshop's gremlin drones.
static function string SlotCandidateFields(XComGameState_StaffSlot Slot)
{
	local array<StaffUnitInfo> Units;
	local StaffUnitInfo Info;
	local string S;
	local int Ghosts;

	Units = Slot.GetValidUnitsForSlot();
	foreach Units(Info)
	{
		if (Info.bGhostUnit)
		{
			Ghosts++;
			continue;
		}
		S $= (S == "" ? "" : ",") $ Info.UnitRef.ObjectID;
		if (Info.PairUnitRef.ObjectID != 0)
			S $= "+" $ Info.PairUnitRef.ObjectID;
	}
	S = "|candidates=" $ S;
	if (Ghosts > 0)
		S $= "|ghosts=" $ Ghosts;
	return S;
}

// Writes installed upgrades, the upgrade being built, and the list of UIChooseUpgrade.
function ExportFacilityUpgrades(XComGameState_HeadquartersXCom XComHQ, XComGameState_HeadquartersRoom Room, XComGameState_FacilityXCom Facility)
{
	local XComGameStateHistory History;
	local XComGameState_FacilityUpgrade UpState;
	local XComGameState_HeadquartersProjectUpgradeFacility UpProj;
	local array<X2FacilityUpgradeTemplate> Buildable;
	local X2FacilityUpgradeTemplate UT;
	local StateObjectReference Ref;
	local array<name> Installed;
	local bool bBuilding, bHasPower, bCanBuild;
	local int Discount;
	local string S;

	History = `XCOMHISTORY;

	foreach Facility.Upgrades(Ref)
	{
		UpState = XComGameState_FacilityUpgrade(History.GetGameStateForObjectID(Ref.ObjectID));
		if (UpState == none || UpState.GetMyTemplate() == none)
			continue;
		Installed.AddItem(UpState.GetMyTemplateName());
		Emit("R_UPGRADE|room_id=" $ Room.ObjectID $ "|status=installed"
			$ "|upgrade=" $ Esc(UpState.GetMyTemplate().DisplayName)
			$ "|upgrade_t=" $ UpState.GetMyTemplateName());
	}

	foreach XComHQ.Projects(Ref)
	{
		UpProj = XComGameState_HeadquartersProjectUpgradeFacility(History.GetGameStateForObjectID(Ref.ObjectID));
		if (UpProj == none || UpProj.AuxilaryReference.ObjectID != Facility.ObjectID)
			continue;
		bBuilding = true;
		UpState = XComGameState_FacilityUpgrade(History.GetGameStateForObjectID(UpProj.ProjectFocus.ObjectID));
		Emit("R_UPGRADE|room_id=" $ Room.ObjectID $ "|status=building"
			$ "|upgrade=" $ Esc(UpgradeName(UpState))
			$ "|upgrade_t=" $ (UpState != none ? UpState.GetMyTemplateName() : '')
			$ ProjectTimeFields(UpProj));
	}

	// Facility.CanUpgrade(): no new upgrade while one is being built
	if (bBuilding)
		return;

	Buildable = Facility.GetBuildableUpgrades();   // read-only filter
	foreach Buildable(UT)
	{
		Discount = XComHQ.GetPendingFacilityDiscountPercent(UT.DataName);
		// UIChooseUpgrade.HasEnoughPower
		bHasPower = (UT.iPower >= 0 || Room.HasShieldedPowerCoil()
			|| (XComHQ.GetPowerConsumed() - UT.iPower) <= XComHQ.GetPowerProduced());
		bCanBuild = (Installed.Find(UT.DataName) == INDEX_NONE) && bHasPower
			&& XComHQ.MeetsRequirmentsAndCanAffordCost(UT.Requirements, UT.Cost, XComHQ.FacilityUpgradeCostScalars, Discount);

		S = "R_UPGRADE|room_id=" $ Room.ObjectID $ "|status=available";
		S $= "|upgrade=" $ Esc(UT.DisplayName);
		S $= "|upgrade_t=" $ UT.DataName;
		S $= CostFields(XComHQ, UT.Cost, XComHQ.FacilityUpgradeCostScalars, Discount);
		S $= "|power=" $ UT.iPower;
		S $= "|has_power=" $ (bHasPower ? "1" : "0");
		if (UT.UpkeepCost > 0)
			S $= "|upkeep=" $ UT.UpkeepCost;
		if (Installed.Find(UT.DataName) != INDEX_NONE)
			S $= "|already_installed=1";
		S $= "|can_build=" $ (bCanBuild ? "1" : "0");
		S $= "|req=" $ Esc(class'UIUtilities_Strategy'.static.GetStrategyReqString(UT.Requirements));
		S $= HoursFields(EstimateUpgradeHours(XComHQ, Room, UT), UT.GetPointsToComplete() == 0);
		S $= "|summary=" $ Esc(UT.Summary);
		Emit(S);
	}
}

static function string UpgradeName(XComGameState_FacilityUpgrade UpState)
{
	if (UpState == none || UpState.GetMyTemplate() == none)
		return "";
	return UpState.GetMyTemplate().DisplayName;
}

// Estimates upgrade hours the way XComGameState_HeadquartersProjectUpgradeFacility does.
// The work rate is the default rate plus the skill of the room's builder.
static function int EstimateUpgradeHours(XComGameState_HeadquartersXCom XComHQ, XComGameState_HeadquartersRoom Room, X2FacilityUpgradeTemplate UT)
{
	local XComGameState_StaffSlot BuildSlot;
	local XComGameState_Unit Builder;
	local int Points, Work;

	if (UT.GetPointsToComplete() == 0)
		return 0;
	Points = Round(float(UT.GetPointsToComplete()) * `ScaleStrategyArrayFloat(class'X2StrategyGameRulesetDataStructures'.default.UpgradeFacilityProject_TimeScalar));
	Work = XComHQ.XComHeadquarters_DefaultConstructionWorkPerHour;
	if (Room.BuildSlots.Length > 0)
	{
		BuildSlot = Room.GetBuildSlot();
		Builder = (BuildSlot != none) ? BuildSlot.GetAssignedStaff() : none;
		if (Builder != none)
			Work += Builder.GetSkillLevel();
	}
	return (Work > 0) ? (Points / Work) : -1;
}

// Writes the list of UIChooseFacility.
// Room-dependent parts (power coil) assume an ordinary room.
function ExportBuildableFacilities(XComGameState_HeadquartersXCom XComHQ)
{
	local array<X2FacilityTemplate> Templates;
	local X2FacilityTemplate FT;
	local int Discount, SciReq, EngReq;
	local bool bHasPower, bHasStaffing, bCanBuild;
	local string S;

	Templates = class'X2StrategyElementTemplateManager'.static.GetStrategyElementTemplateManager().GetBuildableFacilityTemplates();
	foreach Templates(FT)
	{
		Discount = XComHQ.GetPendingFacilityDiscountPercent(FT.DataName);
		bHasPower = (FT.iPower > 0) || (XComHQ.GetPowerConsumed() + Abs(FT.iPower) <= XComHQ.GetPowerProduced());

		// UIChooseFacility.HasEnoughStaffing
		bHasStaffing = true;
		SciReq = 0;
		EngReq = 0;
		if (FT.CalculateStaffingRequirementFn != none)
		{
			FT.CalculateStaffingRequirementFn(FT, SciReq, EngReq);
			bHasStaffing = (XComHQ.GetEngineeringScore(true) >= EngReq && XComHQ.GetScienceScore(true) >= SciReq);
		}
		bCanBuild = bHasPower && bHasStaffing
			&& XComHQ.MeetsRequirmentsAndCanAffordCost(FT.Requirements, FT.Cost, XComHQ.FacilityBuildCostScalars, Discount);

		S = "FAC_BUILD|facility=" $ Esc(FT.DisplayName);
		S $= "|facility_t=" $ FT.DataName;
		S $= CostFields(XComHQ, FT.Cost, XComHQ.FacilityBuildCostScalars, Discount);
		S $= "|power=" $ FT.iPower;
		S $= "|has_power=" $ (bHasPower ? "1" : "0");
		if (FT.UpkeepCost > 0)
			S $= "|upkeep=" $ FT.UpkeepCost;
		if (SciReq > 0 || EngReq > 0)
			S $= "|staff_req=sci:" $ SciReq $ ",eng:" $ EngReq $ "|has_staffing=" $ (bHasStaffing ? "1" : "0");
		S $= "|can_build=" $ (bCanBuild ? "1" : "0");
		S $= "|req=" $ Esc(class'UIUtilities_Strategy'.static.GetStrategyReqString(FT.Requirements));
		S $= HoursFields(EstimateFacilityBuildHours(XComHQ, FT), false);
		if (FT.bPriority)
			S $= "|priority=1";
		if (FT.bIsUniqueFacility)
			S $= "|unique=1";
		S $= "|summary=" $ Esc(FT.Summary);
		Emit(S);
	}
}

// Estimates build hours the way XComGameState_HeadquartersProjectBuildFacility does.
// It assumes an empty room with no builder assigned.
static function int EstimateFacilityBuildHours(XComGameState_HeadquartersXCom XComHQ, X2FacilityTemplate FT)
{
	local XComGameState_HeadquartersResistance ResHQ;
	local int Points, Work;

	Points = Round(float(FT.GetPointsToComplete()) * `ScaleStrategyArrayFloat(class'X2StrategyGameRulesetDataStructures'.default.BuildFacilityProject_TimeScalar));
	ResHQ = XComGameState_HeadquartersResistance(`XCOMHISTORY.GetSingleGameStateObjectForClass(class'XComGameState_HeadquartersResistance', true));
	Work = Round(XComHQ.ConstructionRate * (ResHQ != none ? ResHQ.GetFacilityBuildScalar() : 1.0));
	return (Work > 0) ? (Points / Work) : -1;
}

//---------------------------------------------------------------------------------------
// Guerrilla Tactics School (GTS): the unlocks that UIOfficerTrainingSchool lists.
// The unlocks come from the GTS facility template's SoldierUnlockTemplates.
// The unlocks are in template order rather than the screen's sort.
//---------------------------------------------------------------------------------------
function ExportGTS(XComGameState_HeadquartersXCom XComHQ)
{
	local X2StrategyElementTemplateManager StratMgr;
	local X2FacilityTemplate GTS;
	local X2SoldierUnlockTemplate Unlock;
	local array<X2SoldierUnlockTemplate> Unlocks;
	local name UnlockName;
	local string S;

	StratMgr = class'X2StrategyElementTemplateManager'.static.GetStrategyElementTemplateManager();
	GTS = X2FacilityTemplate(StratMgr.FindStrategyElementTemplate('OfficerTrainingSchool'));
	if (GTS == none || !XComHQ.HasFacilityByName('OfficerTrainingSchool'))
	{
		Emit("SECTION|name=gts|count=0|status=no_facility");
		return;
	}

	foreach GTS.SoldierUnlockTemplates(UnlockName)
	{
		Unlock = X2SoldierUnlockTemplate(StratMgr.FindStrategyElementTemplate(UnlockName));
		if (Unlock != none)
			Unlocks.AddItem(Unlock);
	}

	Emit("SECTION|name=gts|count=" $ Unlocks.Length);

	foreach Unlocks(Unlock)
	{
		S = "GTS_UNLOCK|unlock=" $ Esc(Unlock.GetDisplayName());
		S $= "|unlock_t=" $ Unlock.DataName;
		// Purchased rows show no cost or requirements on the screen
		if (XComHQ.HasSoldierUnlockTemplate(Unlock.DataName))
		{
			S $= "|purchased=1";
		}
		else
		{
			S $= CostFields(XComHQ, Unlock.Cost, XComHQ.OTSUnlockScalars, XComHQ.GTSPercentDiscount);
			S $= "|can_buy=" $ (XComHQ.MeetsRequirmentsAndCanAffordCost(Unlock.Requirements, Unlock.Cost, XComHQ.OTSUnlockScalars, XComHQ.GTSPercentDiscount) ? "1" : "0");
			S $= "|req=" $ Esc(class'UIUtilities_Strategy'.static.GetStrategyReqString(Unlock.Requirements));
		}
		if (!Unlock.bAllClasses && Unlock.AllowedClasses.Length > 0)
			S $= "|classes=" $ class'XSE_ProjectExport'.static.DisplayNames(Unlock.AllowedClasses, "class")
				$ "|classes_t=" $ JoinNames(Unlock.AllowedClasses);
		S $= "|summary=" $ Esc(Unlock.GetSummary());
		Emit(S);
	}
}

//---------------------------------------------------------------------------------------
// Shared field builders
//---------------------------------------------------------------------------------------

// Hours from now until T, 0 when T has passed.
static function int HoursUntil(TDateTime T)
{
	return Max(class'X2StrategyGameRulesetDataStructures'.static.DifferenceInHours(T, `STRATEGYRULES.GameTime), 0);
}

// Returns "|hours=..|days=..|time=.." in the UI's units.
// Hours: 0 = instant, -1 = stalled, -2 = unknown.
static function string HoursFields(int Hours, bool bInstant)
{
	if (bInstant || Hours == 0)
		return "|hours=0|instant=1";
	if (Hours < 0)
		return "|hours=" $ Hours;
	return "|hours=" $ Hours
		$ "|days=" $ class'X2StrategyGameRulesetDataStructures'.static.HoursToDays(Hours)
		$ "|time=" $ Esc(class'UIUtilities_Text'.static.GetTimeRemainingString(Hours));
}

// Returns "|cost=<UI string>|cost_t=Supplies:30,AlienAlloy:5|afford=0/1".
// The cost is after scalars and discount.
static function string CostFields(XComGameState_HeadquartersXCom XComHQ, StrategyCost Cost, array<StrategyCostScalar> CostScalars, float DiscountPercent)
{
	local string T;

	T = CostTemplates(XComHQ, Cost, CostScalars, DiscountPercent);
	if (T == "")
		return "|cost=|cost_t=|afford=1";

	return "|cost=" $ Esc(class'UIUtilities_Strategy'.static.GetStrategyCostString(Cost, CostScalars, DiscountPercent))
		$ "|cost_t=" $ T
		$ "|afford=" $ (XComHQ.CanAffordAllStrategyCosts(Cost, CostScalars, DiscountPercent) ? "1" : "0");
}

// Returns the cost_t value, "Supplies:30,AlienAlloy:5", after scalars and discount.
// GetScaledStrategyCost only returns a modified copy of the cost.
static function string CostTemplates(XComGameState_HeadquartersXCom XComHQ, StrategyCost Cost, array<StrategyCostScalar> CostScalars, float DiscountPercent)
{
	local StrategyCost Scaled;
	local ArtifactCost C;
	local string T;

	Scaled = XComHQ.GetScaledStrategyCost(Cost, CostScalars, DiscountPercent);
	foreach Scaled.ArtifactCosts(C)
		T $= (T == "" ? "" : ",") $ C.ItemTemplateName $ ":" $ C.Quantity;
	foreach Scaled.ResourceCosts(C)
		T $= (T == "" ? "" : ",") $ C.ItemTemplateName $ ":" $ C.Quantity;
	return T;
}

//---------------------------------------------------------------------------------------
// Resistance network: continents, regions, factions and resistance orders.
// Mirrors UIStrategyMapItem_Region, and UIStrategyMap for the continent bonus.
// Also mirrors the contact and outpost popups of UIAlert, and UIStrategyPolicy.
// Unknown factions only say that they are unknown.
//---------------------------------------------------------------------------------------
function ExportResistance(XComGameState_HeadquartersXCom XComHQ)
{
	local XComGameStateHistory History;
	local XComGameState_HeadquartersResistance ResHQ;
	local XComGameState_Continent Continent;
	local XComGameState_WorldRegion Region;
	local XComGameState_ResistanceFaction Faction;
	local array<XComGameState_Continent> Continents;
	local array<XComGameState_WorldRegion> Regions;
	local array<XComGameState_ResistanceFaction> Factions;
	local StateObjectReference Ref;
	local string S;

	History = `XCOMHISTORY;
	ResHQ = XComGameState_HeadquartersResistance(History.GetSingleGameStateObjectForClass(class'XComGameState_HeadquartersResistance', true));

	foreach History.IterateByClassType(class'XComGameState_Continent', Continent)
		Continents.AddItem(Continent);
	foreach History.IterateByClassType(class'XComGameState_WorldRegion', Region)
		Regions.AddItem(Region);
	if (ResHQ != none)
	{
		foreach ResHQ.Factions(Ref)
		{
			Faction = XComGameState_ResistanceFaction(History.GetGameStateForObjectID(Ref.ObjectID));
			if (Faction != none)
				Factions.AddItem(Faction);
		}
	}

	Emit("SECTION|name=resistance|count=" $ (Continents.Length + Regions.Length + Factions.Length));

	S = "RES_NETWORK";
	S $= "|contacts=" $ XComHQ.GetCurrentResContacts() $ "/" $ XComHQ.GetPossibleResContacts();
	S $= "|contact_researched=" $ (XComHQ.IsContactResearched() ? "1" : "0");
	S $= "|outpost_researched=" $ (XComHQ.IsOutpostResearched() ? "1" : "0");
	if (XComHQ.bInstantContacts)
		S $= "|instant_contacts=1";
	if (XComHQ.bFreeContact)
		S $= "|free_contact=1";
	// End of the month: the supply drop entry of the event list
	if (ResHQ != none)
	{
		S $= "|month_end_h=" $ HoursUntil(ResHQ.MonthIntervalEndTime);
		// Set when a covert action starts, cleared at the end of the month. A plain field.
		S $= "|covert_started_this_month=" $ (ResHQ.bCovertActionStartedThisMonth ? "1" : "0");
		// Set by SaveNextCovertActionAmbushTime after a covert action ambush mission (win or lose):
		// no ambush until NextCovertActionAmbushTime. Plain fields, cleared in Update when the time passes.
		if (ResHQ.bCovertActionSafeguardActive)
			S $= "|ambush_safe_h=" $ HoursUntil(ResHQ.NextCovertActionAmbushTime);
	}
	Emit(S);

	foreach Continents(Continent)
		ExportContinent(Continent);
	foreach Regions(Region)
		ExportRegion(XComHQ, Region);
	foreach Factions(Faction)
		ExportFaction(Faction);
	if (ResHQ != none)
		ExportResistanceOrders(ResHQ, Factions);
}

function ExportContinent(XComGameState_Continent Continent)
{
	local XComGameState_StrategyCard Card;
	local string S;

	S = "CONTINENT|continent_id=" $ Continent.ObjectID;
	S $= "|continent=" $ Esc(Continent.GetMyTemplate().DisplayName);
	S $= "|continent_t=" $ Continent.GetMyTemplateName();
	if (Continent.ShouldBeVisible())   // the map shows continent info once radio relays are researched
	{
		S $= "|res_level=" $ Continent.GetResistanceLevel() $ "/" $ Continent.GetMaxResistanceLevel();
		S $= "|relays=" $ Continent.GetNumRadioTowers() $ "/" $ Continent.GetMaxRadioTowers();
		Card = Continent.GetContinentBonusCard();
		if (Card != none)
		{
			S $= "|bonus=" $ Esc(Card.GetDisplayName());
			S $= "|bonus_t=" $ Card.GetMyTemplateName();
			S $= "|bonus_summary=" $ Esc(Card.GetSummaryText());
		}
		S $= "|bonus_active=" $ (Continent.bContinentBonusActive ? "1" : "0");
	}
	else
	{
		S $= "|hidden=1";
		// The bonus card is dealt at campaign start. The map does not show the card yet.
		// The card is a spoiler.
		Card = Continent.GetContinentBonusCard();
		if (Card != none)
		{
			S $= "|hidden_bonus=" $ Esc(Card.GetDisplayName());
			S $= "|hidden_bonus_t=" $ Card.GetMyTemplateName();
			S $= "|hidden_bonus_summary=" $ Esc(Card.GetSummaryText());
		}
	}
	Emit(S);
}

function ExportRegion(XComGameState_HeadquartersXCom XComHQ, XComGameState_WorldRegion Region)
{
	local XComGameState_AdventChosen Chosen;
	local StateObjectReference Ref;
	local int MinDays, MaxDays;
	local string S, Linked;

	S = "REGION|region_id=" $ Region.ObjectID;
	S $= "|region=" $ Esc(Region.GetDisplayName());
	S $= "|region_t=" $ Region.GetMyTemplateName();
	S $= "|continent_id=" $ Region.Continent.ObjectID;
	S $= "|level=" $ ResLevelName(Region.ResistanceLevel);
	if (XComHQ.StartingRegion.ObjectID == Region.ObjectID)
		S $= "|res_hq=1";

	foreach Region.LinkedRegions(Ref)
		Linked $= (Linked == "" ? "" : ",") $ Ref.ObjectID;
	S $= "|linked=" $ Linked;

	// The map draws a region label only from "unlocked" on. See UIStrategyMapItem_Region.ShouldDrawUI.
	if (Region.ResistanceLevel >= eResLevel_Unlocked)
	{
		if (Region.bCanScanForContact || Region.HaveMadeContact())
			S $= "|supply=" $ Region.GetSupplyDropReward(true);

		Chosen = Region.GetControllingChosen();
		if (Chosen != none && Chosen.bMetXCom && !Chosen.bDefeated && Region.HaveMadeContact())
			S $= "|chosen=" $ Esc(Chosen.GetChosenClassName()) $ "|chosen_t=" $ Chosen.GetMyTemplateName();

		if (Region.bCanScanForContact || Region.bCanScanForOutpost)
		{
			S $= "|scan=" $ (Region.bCanScanForContact ? "contact" : "outpost");
			S $= "|scan_hours=" $ Region.GetNumScanHoursRemaining();
			S $= "|scan_days=" $ Region.GetNumScanDaysRemaining();
		}

		// Contact button and popup (UIAlert.BuildContactAlert)
		if (XComHQ.IsContactResearched() && Region.ResistanceLevel == eResLevel_Unlocked && !Region.bCanScanForContact)
		{
			S $= "|next=contact";
			S $= CostFields(XComHQ, Region.CalcContactCost(), Region.ContactCostScalars, 0);
			S $= "|has_capacity=" $ (XComHQ.GetRemainingContactCapacity() > 0 ? "1" : "0");
			if (XComHQ.bInstantContacts)
			{
				S $= "|next_days=0";
			}
			else
			{
				Region.MakeContactETA(MinDays, MaxDays);
				S $= "|next_days=" $ MinDays $ (MinDays == MaxDays ? "" : "-" $ MaxDays);
			}
			S $= "|supply_after=" $ Region.GetSupplyDropReward(true);
		}
		// Radio relay button and popup (UIAlert.BuildOutpostAlert)
		else if (XComHQ.IsOutpostResearched() && Region.ResistanceLevel == eResLevel_Contact && !Region.bCanScanForOutpost)
		{
			S $= "|next=outpost";
			S $= CostFields(XComHQ, Region.CalcOutpostCost(), Region.OutpostCostScalars, 0);
			Region.BuildHavenETA(MinDays, MaxDays);
			S $= "|next_days=" $ MinDays $ (MinDays == MaxDays ? "" : "-" $ MaxDays);
			S $= "|supply_after=" $ Region.GetSupplyDropReward(, true);
		}
	}
	Emit(S);
}

static function string ResLevelName(EResistanceLevelType Level)
{
	switch (Level)
	{
	case eResLevel_Locked:   return "locked";
	case eResLevel_Unlocked: return "unlocked";
	case eResLevel_Contact:  return "contact";
	case eResLevel_Outpost:  return "outpost";
	}
	return "unknown";
}

function ExportFaction(XComGameState_ResistanceFaction Faction)
{
	local X2SoldierClassTemplate HeroClass;
	local string S;

	S = "FACTION|faction_id=" $ Faction.ObjectID;
	// UIStrategyPolicy and UICovertActions only show a faction after its HQ reveal.
	if (!Faction.bSeenFactionHQReveal)
	{
		Emit(S $ "|known=0");
		return;
	}

	S $= "|known=1";
	S $= "|faction=" $ Esc(Faction.GetFactionTitle());
	S $= "|faction_t=" $ Faction.GetMyTemplateName();
	S $= "|faction_name=" $ Esc(Faction.FactionName);
	S $= "|influence=" $ Esc(Faction.GetInfluenceString());
	S $= "|influence_level=" $ int(Faction.GetInfluence());
	S $= "|order_slots=" $ Faction.GetNumCardSlots();
	if (Faction.GetInfluence() < eFactionInfluence_Influential)
		S $= "|next_slot_locked=1";
	// The faction's hero class. GetChampionClassName only returns a template field.
	HeroClass = class'X2SoldierClassTemplateManager'.static.GetSoldierClassTemplateManager().FindSoldierClassTemplate(Faction.GetChampionClassName());
	if (HeroClass != none)
		S $= "|hero_class=" $ Esc(HeroClass.DisplayName) $ "|hero_class_t=" $ HeroClass.DataName;
	Emit(S);
}

// Writes the resistance orders in play, then the hand.
// Orders in play come from the wild-card column first, then from each known faction.
function ExportResistanceOrders(XComGameState_HeadquartersResistance ResHQ, array<XComGameState_ResistanceFaction> Factions)
{
	local XComGameState_ResistanceFaction Faction;
	local array<StateObjectReference> Cards;
	local StateObjectReference Ref;
	local int i;

	Cards = ResHQ.GetWildCardSlots();
	for (i = 0; i < Cards.Length; i++)
		ExportOrderCard("R_ORDER|column=wild|slot=" $ i, Cards[i]);

	foreach Factions(Faction)
	{
		if (!Faction.bSeenFactionHQReveal)
			continue;
		Cards = Faction.GetCardSlots();
		for (i = 0; i < Cards.Length; i++)
			ExportOrderCard("R_ORDER|column=" $ Faction.GetMyTemplateName() $ "|slot=" $ i, Cards[i]);
	}

	Cards = ResHQ.GetHandCards();
	foreach Cards(Ref)
		ExportOrderCard("R_HAND", Ref);
}

function ExportOrderCard(string Prefix, StateObjectReference CardRef)
{
	local XComGameState_StrategyCard Card;
	local string S;

	Card = XComGameState_StrategyCard(`XCOMHISTORY.GetGameStateForObjectID(CardRef.ObjectID));
	S = Prefix;
	if (Card == none)
	{
		S $= "|empty=1";
	}
	else
	{
		S $= "|card=" $ Esc(Card.GetDisplayName());
		S $= "|card_t=" $ Card.GetMyTemplateName();
		S $= "|card_faction_t=" $ Card.GetAssociatedFactionName();
		S $= "|summary=" $ Esc(Card.GetSummaryText());
	}
	Emit(S);
}

//---------------------------------------------------------------------------------------
// Covert actions: the list of UICovertActions with what its panels show.
// For risks, only the risk level text the screen shows is exported.
// Never exported: which risks will actually happen, or their exact chances.
// Which risks will happen is rolled in advance.
//---------------------------------------------------------------------------------------
function ExportCovertActions(XComGameState_HeadquartersXCom XComHQ)
{
	local XComGameState_CovertAction Action;
	local XComGameState_ResistanceFaction Faction;
	local array<XComGameState_CovertAction> Actions;
	local array<int> Unchecked;
	local bool bInProgress;
	local int NotChecked;
	local int i;

	foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_CovertAction', Action)
	{
		Faction = Action.GetFaction();
		if (Faction == none)
			continue;
		if (Faction.CovertActions.Find('ObjectID', Action.ObjectID) == INDEX_NONE &&
			Faction.GoldenPathActions.Find('ObjectID', Action.ObjectID) == INDEX_NONE)
			continue;

		if (Action.bStarted)
		{
			Actions.InsertItem(0, Action);
			Unchecked.InsertItem(0, 0);
			bInProgress = true;
		}
		else if (Action.GetMyTemplate().bGoldenPath || Faction.bSeenFactionHQReveal)
		{
			NotChecked = 0;
			if (IsCovertActionDisplayed(Action, Faction, NotChecked))
			{
				Actions.AddItem(Action);
				Unchecked.AddItem(NotChecked);
			}
		}
	}

	Emit("SECTION|name=covert_actions|count=" $ Actions.Length);
	for (i = 0; i < Actions.Length; i++)
		ExportCovertAction(XComHQ, Actions[i], bInProgress, Unchecked[i] != 0);
}

// Returns whether the action can be displayed.
// It is XComGameState_CovertAction.CanActionBeDisplayed() without its side effect.
// The side effect: some reward checks roll a random number.
// These are the engineer and scientist reward checks.
// Only the checks known to be read-only are called.
// Any other reward with a check is assumed available and flagged.
static function bool IsCovertActionDisplayed(XComGameState_CovertAction Action, XComGameState_ResistanceFaction Faction, out int NotChecked)
{
	local X2CovertActionTemplate T;
	local X2StrategyElementTemplateManager StratMgr;
	local X2RewardTemplate RT;
	local name RewardName;

	T = Action.GetMyTemplate();
	if (!T.bGoldenPath && !T.bDisplayRequiresAvailable)
		return true;

	StratMgr = class'X2StrategyElementTemplateManager'.static.GetStrategyElementTemplateManager();
	foreach T.Rewards(RewardName)
	{
		RT = X2RewardTemplate(StratMgr.FindStrategyElementTemplate(RewardName));
		if (RT == none || RT.IsRewardAvailableFn == none)
			continue;
		if (!IsSafeRewardCheck(RewardName))
		{
			NotChecked = 1;
			continue;
		}
		if (!RT.IsRewardAvailableFn(none, Faction.GetReference()))
			return false;
	}
	return true;
}

static function bool IsSafeRewardCheck(name RewardName)
{
	switch (RewardName)
	{
	case 'Reward_FactionInfluence':
	case 'Reward_RevealStronghold':
	case 'Reward_UnlockStronghold':
	case 'Reward_CancelChosenActivity':
	case 'Reward_RemoveDoom':
	case 'Reward_FindFaction':
	case 'Reward_FindFarthestFaction':
		return true;
	}
	return false;
}

function ExportCovertAction(XComGameState_HeadquartersXCom XComHQ, XComGameState_CovertAction Action, bool bAnyInProgress, bool bNotChecked)
{
	local XComGameState_ResistanceFaction Faction;
	local X2StrategyElementTemplateManager StratMgr;
	local X2CovertActionRiskTemplate RiskTemplate;
	local array<StrategyCostScalar> NoScalars;
	local array<string> Labels, Values;
	local string S, Status, Risks, RisksT;
	local int i;

	Faction = Action.GetFaction();
	if (Action.bStarted)
		Status = "in_progress";
	else if (bAnyInProgress)
		Status = "blocked";               // another covert action is running
	else if (Action.RequiredFactionInfluence > Faction.GetInfluence())
		Status = "influence_required";
	else
		Status = "available";

	S = "COVERT|action_id=" $ Action.ObjectID $ "|status=" $ Status;
	S $= "|faction=" $ Esc(Faction.GetFactionTitle());
	S $= "|faction_t=" $ Faction.GetMyTemplateName();
	S $= "|objective=" $ Esc(Action.GetObjective());
	S $= "|action=" $ Esc(Action.GetDisplayName());
	S $= "|action_t=" $ Action.GetMyTemplateName();
	if (Action.bNewAction)
		S $= "|new=1";
	// Also when blocked by another running action, so the missing influence is not hidden behind blocked.
	if (Action.RequiredFactionInfluence > Faction.GetInfluence())
		S $= "|req_influence=" $ Esc(Faction.FactionInfluenceStrings[int(Action.RequiredFactionInfluence)]);
	if (bNotChecked)
		S $= "|availability_unchecked=1";

	S $= "|hours=" $ Action.GetNumHoursRemaining() $ "|days=" $ Action.GetNumDaysRemaining();
	if (Action.bBondmateDurationBonusApplied)
		S $= "|bond_bonus=1";
	S $= "|location=" $ Esc(Action.GetLocationDisplayString());
	if (Action.RewardRefs.Length > 0)
	{
		S $= "|reward=" $ Esc(Action.GetRewardDescriptionString());
		S $= "|reward_details=" $ Esc(Action.GetRewardDetailsString());
	}
	NoScalars.Length = 0;
	S $= CostFields(XComHQ, Action.GetMyTemplate().Cost, NoScalars, 0);
	if (!Action.bStarted)
		S $= "|can_begin=" $ (Action.CanBeginAction() ? "1" : "0");

	// Risks are hidden until the first covert action tutorial is done (UICovertActions.RefreshRisksPanel).
	if (class'XComGameState_HeadquartersXCom'.static.IsObjectiveCompleted('XP2_M0_FirstCovertActionTutorial'))
	{
		Action.GetRisksStrings(Labels, Values);
		for (i = 0; i < Labels.Length; i++)
			Risks $= (Risks == "" ? "" : ", ") $ Labels[i] $ ": " $ Values[i];

		StratMgr = class'X2StrategyElementTemplateManager'.static.GetStrategyElementTemplateManager();
		for (i = 0; i < Action.Risks.Length; i++)
		{
			RiskTemplate = X2CovertActionRiskTemplate(StratMgr.FindStrategyElementTemplate(Action.Risks[i].RiskTemplateName));
			if (RiskTemplate != none && Action.NegatedRisks.Find(Action.Risks[i].RiskTemplateName) == INDEX_NONE)
				RisksT $= (RisksT == "" ? "" : ",") $ Action.Risks[i].RiskTemplateName $ ":" $ Action.Risks[i].Level;
		}
		S $= "|risks=" $ Esc(Risks) $ "|risks_t=" $ RisksT;
		if (Action.HasAmbushRisk())
			S $= "|ambush=1";
		if (!Action.bStarted)
			S $= RiskUpFields(Action, Faction);
	}
	Emit(S);

	for (i = 0; i < Action.StaffSlots.Length; i++)
	{
		if (Action.ShouldStaffSlotBeDisplayed(i))
			ExportCovertStaffSlot(Action, i);
	}
	for (i = 0; i < Action.CostSlots.Length; i++)
	{
		if (Action.ShouldCostSlotBeDisplayed(i))
			ExportCovertCostSlot(XComHQ, Action, i);
	}
}

// Returns risk_up / risk_up_t / level_stale for an action that has not started.
// Two things raise risks, see XComGameState_CovertAction.CreateRisks and AddRisk:
// - chosen: the faction's rival Chosen is at Sentinel knowledge or higher
//   (ShouldIncreaseCovertActionRisks). Every risk of the action gets +CovertActionRiskIncrease.
// - dark_event: a dark event put the risk on every action (ResHQ.CovertActionDarkEventRisks)
//   although the action template does not have it.
// level_stale: when the rival Chosen reaches Sentinel, HandleKnowledgeLevelChange adds the increase
// straight into ChanceToOccur of the actions not started, and does not recompute Level. Risks of
// actions created afterwards carry the increase in ChanceToOccurModifier instead, and their Level
// includes it. So a risk whose modifier lacks the increase while the Chosen is at Sentinel has a
// shown level lower than its real chance. The chances themselves are never written.
// The reason texts are fixed Chinese strings, written already escaped:
// "Chosen knowledge" (U+5929 9009 8005 77E5 8BC6) and "dark event" (U+9ED1 6697 4E8B 4EF6).
static function string RiskUpFields(XComGameState_CovertAction Action, XComGameState_ResistanceFaction Faction)
{
	local X2StrategyElementTemplateManager StratMgr;
	local X2CovertActionRiskTemplate RiskTemplate;
	local XComGameState_HeadquartersResistance ResHQ;
	local XComGameState_AdventChosen Rival;
	local array<name> TemplateRisks;
	local string Names, Templates;
	local bool bChosen, bStale;
	local int i;

	StratMgr = class'X2StrategyElementTemplateManager'.static.GetStrategyElementTemplateManager();
	ResHQ = XComGameState_HeadquartersResistance(`XCOMHISTORY.GetSingleGameStateObjectForClass(class'XComGameState_HeadquartersResistance', true));
	Rival = (Faction != none) ? Faction.GetRivalChosen() : none;
	bChosen = Rival != none && Rival.ShouldIncreaseCovertActionRisks();
	TemplateRisks = Action.GetMyTemplate().Risks;

	for (i = 0; i < Action.Risks.Length; i++)
	{
		RiskTemplate = X2CovertActionRiskTemplate(StratMgr.FindStrategyElementTemplate(Action.Risks[i].RiskTemplateName));
		if (RiskTemplate == none || Action.NegatedRisks.Find(Action.Risks[i].RiskTemplateName) != INDEX_NONE)
			continue;
		if (bChosen)
		{
			Names $= (Names == "" ? "" : ",") $ Esc(RiskTemplate.RiskName) $ ":\\u5929\\u9009\\u8005\\u77E5\\u8BC6";
			Templates $= (Templates == "" ? "" : ",") $ RiskTemplate.DataName $ ":chosen";
			if (Action.Risks[i].ChanceToOccurModifier < class'XComGameState_AdventChosen'.default.CovertActionRiskIncrease)
				bStale = true;
		}
		if (ResHQ != none && ResHQ.CovertActionDarkEventRisks.Find(RiskTemplate.DataName) != INDEX_NONE
			&& TemplateRisks.Find(RiskTemplate.DataName) == INDEX_NONE)
		{
			Names $= (Names == "" ? "" : ",") $ Esc(RiskTemplate.RiskName) $ ":\\u9ED1\\u6697\\u4E8B\\u4EF6";
			Templates $= (Templates == "" ? "" : ",") $ RiskTemplate.DataName $ ":dark_event";
		}
	}
	if (Templates == "")
		return "";
	return "|risk_up=" $ Names $ "|risk_up_t=" $ Templates $ (bStale ? "|level_stale=1" : "");
}

// One staff slot of a covert action (UICovertActionStaffSlot.UpdateData).
function ExportCovertStaffSlot(XComGameState_CovertAction Action, int Index)
{
	local XComGameState_StaffSlot Slot;
	local XComGameState_Reward Reward;
	local string S;

	Slot = Action.GetStaffSlot(Index);
	if (Slot == none)
		return;
	Reward = XComGameState_Reward(`XCOMHISTORY.GetGameStateForObjectID(Action.StaffSlots[Index].RewardRef.ObjectID));

	S = "CA_STAFF|action_id=" $ Action.ObjectID $ "|slot=" $ Index;
	if (Action.StaffSlots[Index].bOptional)
		S $= "|optional=1";
	else
		S $= "|required=1";
	if (Action.StaffSlots[Index].bFame)
		S $= "|famous=1";

	if (Slot.IsEngineerSlot())       S $= "|type=engineer";
	else if (Slot.IsScientistSlot()) S $= "|type=scientist";
	else                             S $= "|type=soldier";
	S $= "|slot_t=" $ Slot.GetMyTemplateName();

	if (Slot.IsSlotFilled())
	{
		S $= "|unit=" $ Esc(Slot.GetNameDisplayString());
		S $= "|unit_id=" $ Slot.GetAssignedStaffRef().ObjectID;
	}
	else
	{
		S $= "|empty=1|label=" $ Esc(Slot.GetNameDisplayString());
		if (Slot.RequiredMinRank > 0)
			S $= "|min_rank=" $ Slot.RequiredMinRank;
		if (Slot.RequiredClass != '')
			S $= "|req_class_t=" $ Slot.RequiredClass;
		// Same list as R_STAFF: every crew member passing the slot's IsUnitValidForSlotFn (the
		// check UIPersonnel_CovertAction uses to grey out soldiers). The covert validators only
		// read unit state. Covert slots have no room, so no ghosts.
		if (!Action.bStarted)
			S $= SlotCandidateFields(Slot);
	}

	if (Reward != none && !Action.bCompleted)
	{
		S $= "|reward=" $ Esc(Reward.GetRewardPreviewString());
		S $= "|reward_t=" $ Reward.GetMyTemplateName();
	}
	Emit(S);
}

// One optional resource cost of a covert action (UICovertActionCostSlot.UpdateData).
function ExportCovertCostSlot(XComGameState_HeadquartersXCom XComHQ, XComGameState_CovertAction Action, int Index)
{
	local XComGameState_Reward Reward;
	local array<StrategyCostScalar> NoScalars;
	local string S;

	Reward = XComGameState_Reward(`XCOMHISTORY.GetGameStateForObjectID(Action.CostSlots[Index].RewardRef.ObjectID));

	S = "CA_COST|action_id=" $ Action.ObjectID $ "|slot=" $ Index;
	NoScalars.Length = 0;
	S $= CostFields(XComHQ, Action.CostSlots[Index].Cost, NoScalars, 0);
	if (Action.CostSlots[Index].bPurchased)
		S $= "|purchased=1";
	if (Reward != none)
	{
		S $= "|reward=" $ Esc(Reward.GetRewardPreviewString());
		S $= "|reward_t=" $ Reward.GetMyTemplateName();
	}
	Emit(S);
}

//---------------------------------------------------------------------------------------
// Threats: Avatar project, dark events, Chosen.
// This section mirrors UIStrategyMap_HUD, UIAdventOperations and UIChosenInfo.
// From UIStrategyMap_HUD: the doom meter and the lose timer.
// From UIAdventOperations: the dark event cards and the facility / retaliation countdowns.
// Secret dark events keep their secret title.
// Unrevealed Chosen traits stay hidden.
//---------------------------------------------------------------------------------------
function ExportThreats(XComGameState_HeadquartersXCom XComHQ)
{
	local XComGameStateHistory History;
	local XComGameState_HeadquartersAlien AlienHQ;
	local XComGameState_AdventChosen Chosen;
	local array<XComGameState_AdventChosen> AllChosen;
	local XComGameState_DarkEvent DE;
	local array<XComGameState_DarkEvent> PendingDEs, ActiveDEs;
	local array<string> RulerLines;
	local string S;
	local int i;

	History = `XCOMHISTORY;
	AlienHQ = XComGameState_HeadquartersAlien(History.GetSingleGameStateObjectForClass(class'XComGameState_HeadquartersAlien', true));
	if (AlienHQ == none)
	{
		Emit("SECTION|name=threats|count=0|status=no_alien_hq");
		return;
	}

	for (i = 0; i < AlienHQ.ChosenDarkEvents.Length; i++)
	{
		DE = XComGameState_DarkEvent(History.GetGameStateForObjectID(AlienHQ.ChosenDarkEvents[i].ObjectID));
		if (DE != none)
			PendingDEs.AddItem(DE);
	}
	for (i = 0; i < AlienHQ.ActiveDarkEvents.Length; i++)
	{
		DE = XComGameState_DarkEvent(History.GetGameStateForObjectID(AlienHQ.ActiveDarkEvents[i].ObjectID));
		if (DE != none)
			ActiveDEs.AddItem(DE);
	}
	foreach History.IterateByClassType(class'XComGameState_AdventChosen', Chosen)
		AllChosen.AddItem(Chosen);
	GetRulerLines(XComHQ, RulerLines);

	// RULES is one counted line.
	Emit("SECTION|name=threats|count=" $ (PendingDEs.Length + ActiveDEs.Length + AllChosen.Length + RulerLines.Length + 1));

	ExportAvatar(AlienHQ);
	ExportRules(AlienHQ);

	foreach PendingDEs(DE)
		ExportDarkEvent(XComHQ, DE, "pending");
	foreach ActiveDEs(DE)
		ExportDarkEvent(XComHQ, DE, "active");

	foreach AllChosen(Chosen)
		ExportChosen(Chosen, AlienHQ);

	foreach RulerLines(S)
		Emit(S);
}

// Fills Lines with RULER lines for Alien Rulers (DLC_2), only those XCOM has seen or killed.
// Without DLC_2 the templates are not found and nothing is written.
// Only XComGame data is read, so the mod does not depend on the DLC_2 script package.
// Seen: the ruler's character group is in SeenCharacterTemplates.
// The Shadow Chamber uses the same check for "unknown".
// Killed: the ruler's dead tag is in XComHQ.TacticalGameplayTags.
// XComGameState_AlienRulerManager.OnEndTacticalPlay adds the dead tag.
// The dead tag is never removed.
// Template names and tags are those of AlienRulerTemplates in DLC_2's XComGameData.ini.
function GetRulerLines(XComGameState_HeadquartersXCom XComHQ, out array<string> Lines)
{
	local X2CharacterTemplateManager CharMgr;
	local X2CharacterTemplate Template;
	local array<name> Rulers, DeadTags;
	local string S;
	local bool bSeen, bDead;
	local int i;

	Rulers.AddItem('ViperKing');
	DeadTags.AddItem('Ruler_ViperKingDead');
	Rulers.AddItem('BerserkerQueen');
	DeadTags.AddItem('Ruler_BerserkerQueenDead');
	Rulers.AddItem('ArchonKing');
	DeadTags.AddItem('Ruler_ArchonKingDead');

	Lines.Length = 0;
	CharMgr = class'X2CharacterTemplateManager'.static.GetCharacterTemplateManager();
	for (i = 0; i < Rulers.Length; i++)
	{
		Template = CharMgr.FindCharacterTemplate(Rulers[i]);
		if (Template == none)
			continue;
		bSeen = XComHQ.HasSeenCharacterTemplate(Template);
		bDead = XComHQ.TacticalGameplayTags.Find(DeadTags[i]) != INDEX_NONE;
		if (!bSeen && !bDead)
			continue;
		S = "RULER|ruler=" $ Esc(Template.strCharacterName) $ "|ruler_t=" $ Rulers[i];
		S $= "|seen=" $ (bSeen ? "1" : "0");
		if (bDead)
			S $= "|defeated=1";
		Lines.AddItem(S);
	}
}

function ExportAvatar(XComGameState_HeadquartersAlien AlienHQ)
{
	local XComGameState_MissionSite Mission;
	local XComGameState_MissionCalendar Calendar;
	local XComGameState_WorldRegion Region;
	local TDateTime RetalDate;
	local int Days, Hours, Minutes, Seconds, Weeks;
	local string S;

	S = "AVATAR";
	S $= "|doom=" $ AlienHQ.GetCurrentDoom() $ "/" $ AlienHQ.GetMaxDoom();
	// UIStrategyMap_HUD only draws the meter once there is doom or the player has seen it.
	if (AlienHQ.AIMode != "Lose" && AlienHQ.GetCurrentDoom(true) <= 0 && !AlienHQ.bHasSeenDoomMeter)
		S $= "|meter_hidden=1";
	if (AlienHQ.AIMode == "Lose" && AlienHQ.AtMaxDoom())
	{
		AlienHQ.GetTimerDisplayValues(Days, Hours, Minutes, Seconds);
		S $= "|lose_timer=" $ Days $ "d" $ Hours $ "h" $ Minutes $ "m";
	}
	// While bAcceleratingDoom is set, all doom timers run faster.
	// The flag is set when a mission expires (StartAcceleratingDoom).
	// The next tactical mission clears the flag. The game tells the player in a popup.
	if (AlienHQ.bAcceleratingDoom)
		S $= "|accelerating=1";
	// Spoiler: hours to the next doom pip.
	// There is one timer for all alien facilities and one for the fortress.
	// The facility is chosen when the facility timer fires.
	// The values are the stored end times, read only.
	// While the lose countdown runs, PauseDoomTimers moves the end times to the year 9999 and keeps
	// the flags set. The timers are not running then, so nothing is written.
	if (AlienHQ.bGeneratingFacilityDoom && AlienHQ.FacilityDoomIntervalEndTime.m_iYear != 9999)
		S $= "|facility_doom_h=" $ HoursUntil(AlienHQ.FacilityDoomIntervalEndTime);
	if (AlienHQ.bGeneratingFortressDoom && AlienHQ.FortressDoomIntervalEndTime.m_iYear != 9999)
		S $= "|fortress_doom_h=" $ HoursUntil(AlienHQ.FortressDoomIntervalEndTime);

	// Countdowns in the header of the Dark Events screen (UIAdventOperations.BuildTitlePanel)
	if (AlienHQ.bHasSeenFacility && AlienHQ.bBuildingFacility && AlienHQ.AIMode != "Lose")
	{
		Weeks = class'X2StrategyGameRulesetDataStructures'.static.DifferenceInDays(AlienHQ.FacilityBuildEndTime, `STRATEGYRULES.GameTime) / 7;
		S $= "|new_facility_weeks=" $ Weeks;   // 0 = "imminent"
	}
	Calendar = XComGameState_MissionCalendar(`XCOMHISTORY.GetSingleGameStateObjectForClass(class'XComGameState_MissionCalendar', true));
	if (AlienHQ.bHasSeenRetaliation && Calendar != none && Calendar.GetNextDateForMissionSource('MissionSource_Retaliation', RetalDate))
	{
		Weeks = class'X2StrategyGameRulesetDataStructures'.static.DifferenceInDays(RetalDate, `STRATEGYRULES.GameTime) / 7;
		S $= "|retaliation_weeks=" $ Weeks;    // 0 = "imminent"
	}
	// Missions since any Chosen was on a mission, for all of XCOM: XComGameStateContext_StrategyGameRule.UpdateChosen
	// sets it to 0 after a mission with a Chosen and adds 1 after any other. CanChosenAppear (private) compares it
	// with RULES.chosen_gap; below it appear_pct is 0 (ChosenAppearPct). Only while the Chosen are active.
	if (AlienHQ.bChosenActive)
		S $= "|chosen_missions_since=" $ AlienHQ.MissionsSinceChosen;
	Emit(S);

	// Doom pips shown on map pins (alien facilities and other available missions).
	foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_MissionSite', Mission)
	{
		if (!Mission.Available || Mission.Doom <= 0)
			continue;
		Region = Mission.GetWorldRegion();
		S = "DOOM_SOURCE|mission_id=" $ Mission.ObjectID;
		S $= "|source_t=" $ Mission.Source;
		S $= "|region=" $ Esc(Region != none ? Region.GetDisplayName() : "");
		S $= "|doom=" $ Mission.Doom;
		Emit(S);
	}
}

function ExportDarkEvent(XComGameState_HeadquartersXCom XComHQ, XComGameState_DarkEvent DE, string ListName)
{
	local array<StrategyCostScalar> NoScalars;
	local StateObjectReference NoneRef;
	local X2DarkEventTemplate Template;
	local string S;
	local bool bForever, bSupplyDrop;

	// Second wave "Playing for Keeps" turns off both ways an active event ends
	// (AlienHQ.UpdateDarkEvents, DeactivateEndOfMonthEvents).
	Template = DE.GetMyTemplate();
	bForever = Template.bInfiniteDuration || `SecondWaveEnabled('PlayingForKeeps');
	bSupplyDrop = !bForever && Template.bLastsUntilNextSupplyDrop;

	S = "DARK_EVENT|de_id=" $ DE.ObjectID $ "|list=" $ ListName;
	S $= "|de=" $ Esc(DE.GetDisplayName());   // secret events: the secret title only
	if (DE.bSecretEvent)
	{
		NoScalars.Length = 0;
		S $= "|secret=1";
		S $= CostFields(XComHQ, DE.RevealCost, NoScalars, 0);
	}
	else
	{
		S $= "|de_t=" $ DE.GetMyTemplateName();
		S $= "|summary=" $ Esc(DE.GetSummary());
		if (DE.ChosenRef != NoneRef)
			S $= "|chosen=1";
		// How long the event lasts once active. AlienHQ.UpdateDarkEvents puts an event on the
		// active list only when it has one of these; only MaxDurationDays starts a timer.
		if (Template.MaxDurationDays > 0 || Template.bLastsUntilNextSupplyDrop || Template.bInfiniteDuration)
		{
			if (bForever)
				S $= "|infinite=1";
			else if (bSupplyDrop)
				S $= "|until_supply_drop=1";
			else
				S $= "|dur_d=" $ Template.MinDurationDays $ "-" $ Template.MaxDurationDays;
		}
	}
	// Spoiler: EndDateTime is the activation time on the pending list and the expiry on the
	// active list. Both were rolled (StartActivationTimer, StartDurationTimer). Active events
	// that never expire or end with the supply drop have no expiry. PauseTimer marks a paused
	// timer with year 9999.
	if ((ListName == "pending" || (!bForever && !bSupplyDrop)) && DE.EndDateTime.m_iYear != 9999)
		S $= "|end_h=" $ HoursUntil(DE.EndDateTime);
	Emit(S);
}

function ExportChosen(XComGameState_AdventChosen Chosen, XComGameState_HeadquartersAlien AlienHQ)
{
	local XComGameState_ResistanceFaction Rival;
	local array<X2AbilityTemplate> Traits;
	local string S;
	local int HuntStage;

	S = "CHOSEN|chosen_id=" $ Chosen.ObjectID;
	// UIChosenInfo lists only Chosen the player has met.
	if (!Chosen.bMetXCom)
	{
		Emit(S $ "|known=0");
		return;
	}

	Rival = Chosen.GetRivalFaction();
	if (Chosen.IsStrongholdMissionAvailable())
		HuntStage = XSE_HUNT_STAGE_STRONGHOLD;
	else if (Rival != none)
		HuntStage = int(Rival.GetInfluence());

	S $= "|known=1";
	S $= "|chosen=" $ Esc(Chosen.GetChosenName());
	S $= "|nickname=" $ Esc(Chosen.GetChosenNickname());
	S $= "|class=" $ Esc(Chosen.GetChosenClassName());
	S $= "|chosen_t=" $ Chosen.GetMyTemplateName();
	if (Chosen.bDefeated)
		S $= "|defeated=1";
	S $= "|knowledge_pct=" $ Chosen.GetKnowledgePercent(true);
	S $= "|encounters=" $ Chosen.GetNumEncounters();
	S $= "|extracts=" $ Chosen.GetNumExtracts();
	S $= "|captured=" $ Chosen.GetNumSoldiersCaptured();
	S $= "|action=" $ Esc(Chosen.GetCurrentMonthActionName());
	S $= "|action_t=" $ (Chosen.GetCurrentMonthAction() != none ? Chosen.GetCurrentMonthAction().GetMyTemplateName() : '');
	S $= "|hunt_stage=" $ HuntStage;    // stronghold fragments shown on the screen (3 = stronghold available)
	if (Rival != none)
		S $= "|rival_faction=" $ Esc(Rival.GetFactionTitle()) $ "|rival_faction_t=" $ Rival.GetMyTemplateName();
	if (!Chosen.bDefeated)
	{
		S $= "|appear_pct=" $ ChosenAppearPct(AlienHQ, Chosen);
		S $= "|missions_since=" $ Chosen.MissionsSinceLastAppearance;
		// Knowledge level (EChosenKnowledge 0-4). Set at end of month (EndOfMonthUpdateKnowledgeLevel);
		// ModifyKnowledgeScore caps the score at the top of the next level until then.
		S $= "|kn_level=" $ int(Chosen.CurrentKnowledgeLevel);
		// Raw knowledge score with this month's gain, the value CalculateKnowledgeLevel compares with
		// MaxScoreAtKnowledgeLevel (RULES.kn_levels). knowledge_pct is it as a percentage of the raider top
		// (GetKnowledgePercent). kn_delta is this month's gain alone: the month-end guarantee clamps it,
		// not the score (EndOfMonthUpdateKnowledgeLevel). GetKnowledgeScore only returns the two fields.
		S $= "|kn_score=" $ Chosen.GetKnowledgeScore(true);
		S $= "|kn_delta=" $ Chosen.MonthKnowledgeDelta;
		// Set by the Decoys and Deceptions order; 0 means no scaling (GetScaledKnowledgeDelta).
		if (Chosen.KnowledgeGainScalar != 0 && Chosen.KnowledgeGainScalar != 1.0)
			S $= "|kn_scalar=" $ Chosen.KnowledgeGainScalar;
	}
	Emit(S);

	Traits = Chosen.GetChosenStrengths();
	ExportChosenTraits(Chosen, Traits, "strength");
	Traits = Chosen.GetChosenWeaknesses();
	ExportChosenTraits(Chosen, Traits, "weakness");
}

// Chance in percent that this Chosen is put on a new, not guaranteed mission in its territory.
// Same rule as XComGameState_HeadquartersAlien.AddChosenTacticalTagsToMission, without the roll:
// Round(GetChosenAppearChance() * ChosenAppearChanceScalar), scalar <= 0 counts as 1, and 0 while
// fewer than MinMissionsBetweenChosenAppearances missions have passed since any Chosen appeared
// (CanChosenAppear, which is private, so it is repeated here). GetChosenAppearChance only reads
// config arrays and MissionsSinceLastAppearance. The roll it is compared with,
// CurrentAppearanceRoll, is never read.
static function int ChosenAppearPct(XComGameState_HeadquartersAlien AlienHQ, XComGameState_AdventChosen Chosen)
{
	local float Scalar;
	local int Pct;

	if (AlienHQ == none || !AlienHQ.bChosenActive)
		return 0;
	if (AlienHQ.MissionsSinceChosen < ChosenGap(AlienHQ))
		return 0;
	Scalar = AlienHQ.ChosenAppearChanceScalar;
	if (Scalar <= 0)
		Scalar = 1.0;
	Pct = Round(float(Chosen.GetChosenAppearChance()) * Scalar);
	return Clamp(Pct, 0, 100);
}

// Missions required since the last Chosen appearance (CanChosenAppear). The index is the number of
// Chosen not defeated, as GetAllChosen(, true) counts them, clamped to the config array.
static function int ChosenGap(XComGameState_HeadquartersAlien AlienHQ)
{
	local XComGameState_AdventChosen Chosen;
	local array<int> Gaps;
	local int i, NumActive;

	Gaps = class'XComGameState_HeadquartersAlien'.default.MinMissionsBetweenChosenAppearances;
	if (Gaps.Length == 0)
		return 0;
	for (i = 0; i < AlienHQ.AdventChosen.Length; i++)
	{
		Chosen = XComGameState_AdventChosen(`XCOMHISTORY.GetGameStateForObjectID(AlienHQ.AdventChosen[i].ObjectID));
		if (Chosen != none && !Chosen.bDefeated)
			NumActive++;
	}
	return Gaps[Min(NumActive, Gaps.Length - 1)];
}

// One RULES line: config constants of the strategy layer, the values the game uses now.
// Ranges are inclusive, as the game rolls them: Min + SYNC_RAND(Max - Min + 1). Nothing is rolled
// here. The ScaleStrategyArray macros only index a config array by difficulty.
function ExportRules(XComGameState_HeadquartersAlien AlienHQ)
{
	local X2ChosenActionTemplate Retribution;
	local AlienFacilityBuildData BuildData;
	local DoomGenData DoomData;
	local DoomAddedData DoomAdd;
	local string S, Levels, Adds;
	local int i, Duration, Variance, Difficulty;

	S = "RULES";
	S $= "|kn_month=" $ class'XComGameState_AdventChosen'.default.GuaranteedKnowledgeGainPerMonth;
	S $= "|kn_capture=" $ class'XComGameState_AdventChosen'.default.KnowledgePerCapture;
	S $= "|kn_extract=" $ class'XComGameState_AdventChosen'.default.KnowledgePerExtract;
	Retribution = X2ChosenActionTemplate(class'X2StrategyElementTemplateManager'.static.GetStrategyElementTemplateManager().FindStrategyElementTemplate('ChosenAction_Retribution'));
	if (Retribution != none)
		S $= "|kn_retaliation=" $ Retribution.MinKnowledgeGain
			$ (Retribution.MaxKnowledgeGain != Retribution.MinKnowledgeGain ? "-" $ Retribution.MaxKnowledgeGain : "");
	// Levels Start .. Raider of EChosenKnowledge (0-4). The enum is not visible from this package.
	for (i = 0; i <= 4; i++)
		Levels $= (i == 0 ? "" : ",") $ class'XComGameState_AdventChosen'.default.MaxScoreAtKnowledgeLevel[i];
	S $= "|kn_levels=" $ Levels;

	// Facility doom interval. XComGameState_HeadquartersAlien.GetFacilityDoomData (private) means to
	// pick the entry for the number of facilities, but its loop runs to default.FacilityDoomData.Length.
	// FacilityDoomData is not config and has no default, so the loop never runs and the game always
	// uses entry 0 (one facility). The Highlander has the same code. This mirrors what the game does.
	if (AlienHQ.FacilityDoomData.Length > 0)
	{
		DoomData = AlienHQ.FacilityDoomData[0];
		S $= "|fac_doom_h=" $ DoomData.MinInterval $ "-" $ DoomData.MaxInterval;
	}
	S $= "|fortress_doom_h=" $ AlienHQ.GetMinFortressDoomInterval() $ "-" $ AlienHQ.GetMaxFortressDoomInterval();

	// Doom added per facility tick: DoomToAdd:PercentChance of the strategy difficulty.
	Difficulty = `StrategyDifficultySetting;
	if (Difficulty >= 0 && Difficulty < class'XComGameState_HeadquartersAlien'.default.FacilityDoomAdd.Length)
	{
		DoomAdd = class'XComGameState_HeadquartersAlien'.default.FacilityDoomAdd[Difficulty];
		for (i = 0; i < DoomAdd.DoomChances.Length; i++)
			Adds $= (i == 0 ? "" : ",") $ DoomAdd.DoomChances[i].DoomToAdd $ ":" $ DoomAdd.DoomChances[i].PercentChance;
		S $= "|fac_doom_add=" $ Adds;
	}
	// Same for the fortress tick (StartNextFortressDoomTimer rolls FortressDoomAdd[difficulty]).
	if (Difficulty >= 0 && Difficulty < class'XComGameState_HeadquartersAlien'.default.FortressDoomAdd.Length)
	{
		DoomAdd = class'XComGameState_HeadquartersAlien'.default.FortressDoomAdd[Difficulty];
		Adds = "";
		for (i = 0; i < DoomAdd.DoomChances.Length; i++)
			Adds $= (i == 0 ? "" : ",") $ DoomAdd.DoomChances[i].DoomToAdd $ ":" $ DoomAdd.DoomChances[i].PercentChance;
		S $= "|fortress_doom_add=" $ Adds;
	}
	// Doom a new facility starts with: XComGameState_MissionSite rolls its source's CalculateStartingDoomFn,
	// for MissionSource_AlienNetwork CalculateAlienNetworkStartingDoom, which rolls
	// GetFacilityStartingDoom(), i.e. this config array of the strategy difficulty. Read directly with the
	// same bounds check as above; nothing is rolled.
	if (Difficulty >= 0 && Difficulty < class'X2StrategyElement_DefaultMissionSources'.default.FacilityStartingDoom.Length)
	{
		DoomAdd = class'X2StrategyElement_DefaultMissionSources'.default.FacilityStartingDoom[Difficulty];
		Adds = "";
		for (i = 0; i < DoomAdd.DoomChances.Length; i++)
			Adds $= (i == 0 ? "" : ",") $ DoomAdd.DoomChances[i].DoomToAdd $ ":" $ DoomAdd.DoomChances[i].PercentChance;
		S $= "|fac_start_doom=" $ Adds;
	}

	// AlienNetworkOnSuccess passes GetFacilityDestructionDoomDelay to DelayDoomTimers (facility and
	// fortress doom timers) and DelayFacilityTimer (next facility build). Both getters and
	// GetMaxFacilities only index config arrays by difficulty.
	S $= "|fac_destroy_h=" $ AlienHQ.GetFacilityDestructionDoomDelay();
	S $= "|fac_max=" $ AlienHQ.GetMaxFacilities();

	// Dark event amounts, read through the same static getters the templates use
	// (config arrays of X2StrategyElement_DefaultDarkEvents indexed by difficulty).
	S $= "|de_doom=DarkEvent_MinorBreakthrough:" $ class'X2StrategyElement_DefaultDarkEvents'.static.GetMinorBreakthroughDoom()
		$ ",DarkEvent_MajorBreakthrough:" $ class'X2StrategyElement_DefaultDarkEvents'.static.GetMajorBreakthroughDoom();
	S $= "|de_fac_cut_d=" $ class'X2StrategyElement_DefaultDarkEvents'.static.GetNewConstructionReductionDays();

	// While accelerating, the stored scalar (it multiplies up when another mission expires);
	// otherwise the scalar the next acceleration would start with (GetDoomAccelerateScalar).
	S $= "|doom_accel=" $ (AlienHQ.bAcceleratingDoom ? AlienHQ.DoomAccelerateTimeScalar : AlienHQ.GetDoomAccelerateScalar());

	BuildData = AlienHQ.GetStartingFacilityBuildData();
	S $= "|fac_build_first_d=" $ BuildData.MinBuildDays $ "-" $ BuildData.MaxBuildDays;
	BuildData = AlienHQ.GetMonthlyFacilityBuildData();
	S $= "|fac_build_d=" $ BuildData.MinBuildDays $ "-" $ BuildData.MaxBuildDays;

	// StartLoseTimer: Duration plus or minus SYNC_RAND(Variance), i.e. at most Variance - 1 either way.
	Duration = AlienHQ.GetLoseModeDuration();
	Variance = Max(AlienHQ.GetLoseModeVariance() - 1, 0);
	S $= "|lose_h=" $ (Duration - Variance) $ "-" $ (Duration + Variance);
	// RevertToStartPhase (AlienAI) ends the lose countdown with ResumeDoomTimers(true) and
	// ResumeFacilityTimer(true), which add GetDoomGracePeriod() hours to every running timer. The getter
	// only indexes the DoomProjectGracePeriod config array by difficulty.
	S $= "|doom_grace_h=" $ AlienHQ.GetDoomGracePeriod();

	// ResHQ.OnEndOfMonth calls SetProjectedMonthInterval(GameTime): the next month end is
	// MinSuppliesInterval + SYNC_RAND(Max - Min + 1) hours after the month end really ran. Config only.
	S $= "|month_h=" $ class'XComGameState_HeadquartersResistance'.default.MinSuppliesInterval
		$ "-" $ class'XComGameState_HeadquartersResistance'.default.MaxSuppliesInterval;
	// Sabotage order: while AlienHQ.bSabotaged, AlienHQ.EndOfMonth runs EndOfMonthSabotage first, which
	// removes 1 doom from the fortress if it has any, else from a random available mission with doom.
	// The 1 is a literal in that function (no config); it is repeated here so that tools read it from RULES.
	S $= "|sabotage_doom=1";
	S $= "|hunt_steps=" $ XSE_HUNT_STAGE_STRONGHOLD;

	// Rank names 0 .. GetMaxRank() - 1 (the ranks CheckRank allows), as the covert action slot label
	// names a required rank: X2StrategyElement_XpackStaffSlots.GetCovertActionSoldierNameDisplayString
	// calls GetRankName(RequiredMinRank, ''), i.e. the default rank names of a regular soldier class.
	// GetRankName only reads the localized RankNames (no class template is found for '').
	Levels = "";
	for (i = 0; i < class'X2ExperienceConfig'.static.GetMaxRank(); i++)
		Levels $= (i == 0 ? "" : ",") $ Esc(class'X2ExperienceConfig'.static.GetRankName(i, ''));
	S $= "|rank_names=" $ Levels;

	S $= "|chosen_gap=" $ ChosenGap(AlienHQ);
	Emit(S);
}

function ExportChosenTraits(XComGameState_AdventChosen Chosen, array<X2AbilityTemplate> Traits, string Kind)
{
	local string S;
	local int i;

	for (i = 0; i < Traits.Length; i++)
	{
		if (Traits[i] == none)
			continue;
		S = "CHOSEN_TRAIT|chosen_id=" $ Chosen.ObjectID $ "|kind=" $ Kind $ "|slot=" $ i;
		// Same reveal rule as UIChosenInfo.RefreshDisplay
		if (Traits[i].AbilityRevealEvent == '' || Chosen.RevealedChosenTraits.Find(Traits[i].DataName) != INDEX_NONE)
		{
			S $= "|trait=" $ Esc(Traits[i].LocFriendlyName);
			S $= "|trait_t=" $ Traits[i].DataName;
			S $= "|desc=" $ Esc(Traits[i].LocLongDescription);
		}
		else
		{
			S $= "|hidden=1";
		}
		Emit(S);
	}
}

//---------------------------------------------------------------------------------------
// Event list at the right of the Geoscape (UIEventQueue).
// XComHQ.GetEvents builds the list the way the screen does.
// GetEvents and its helpers only read states and fill the local array.
//---------------------------------------------------------------------------------------
function ExportEvents(XComGameState_HeadquartersXCom XComHQ)
{
	local array<HQEvent> Events;
	local XComGameState_CovertAction Action;
	local string S, Prefix;
	local int i;

	Events.Length = 0;
	XComHQ.GetEvents(Events);
	Prefix = "img:///UILibrary_Common.UIEvent_";

	Emit("SECTION|name=events|count=" $ Events.Length);
	for (i = 0; i < Events.Length; i++)
	{
		S = "EVENT|pos=" $ (i + 1) $ "|text=" $ Esc(Events[i].Data);
		// The icon: staff, science, engineer, construction, psi, resistance
		if (Left(Events[i].ImagePath, Len(Prefix)) == Prefix)
			S $= "|kind=" $ Mid(Events[i].ImagePath, Len(Prefix));
		else
			S $= "|kind=other";
		S $= "|hours=" $ Events[i].Hours;
		if (Events[i].Hours >= 0)
			S $= "|days=" $ class'X2StrategyGameRulesetDataStructures'.static.HoursToDays(Events[i].Hours);
		else if (Events[i].bActionEvent)
			S $= "|prompt=1";   // no covert action running: a hint where to start one
		else
			S $= "|paused=1";
		Action = XComGameState_CovertAction(`XCOMHISTORY.GetGameStateForObjectID(Events[i].ActionRef.ObjectID));
		if (Action != none)
			S $= "|action_id=" $ Action.ObjectID $ "|action_t=" $ Action.GetMyTemplateName();
		Emit(S);
	}
}

//---------------------------------------------------------------------------------------
// Recruit pool (ResistanceHQ.Recruits), as UIRecruitSoldiers lists it.
// The list shows the name, the flag and the supply cost.
// The supply cost comes from GetRecruitSupplyCost, a plain formula.
// Stats and combat intelligence were rolled when the recruit was created.
// The recruit screen does not show stats and combat intelligence. They are spoilers.
//---------------------------------------------------------------------------------------
function ExportRecruits(XComGameState_HeadquartersXCom XComHQ)
{
	local XComGameStateHistory History;
	local XComGameState_HeadquartersResistance ResHQ;
	local array<XComGameState_Unit> Recruits;
	local XComGameState_Unit Unit;
	local X2CountryTemplate Country;
	local StateObjectReference Ref;
	local array<StrategyCostScalar> NoScalars;
	local StrategyCost Cost;
	local ArtifactCost Supplies;
	local string S, CostText;

	History = `XCOMHISTORY;
	ResHQ = XComGameState_HeadquartersResistance(History.GetSingleGameStateObjectForClass(class'XComGameState_HeadquartersResistance', true));
	if (ResHQ != none)
	{
		foreach ResHQ.Recruits(Ref)
		{
			Unit = XComGameState_Unit(History.GetGameStateForObjectID(Ref.ObjectID));
			if (Unit != none)
				Recruits.AddItem(Unit);
		}
		Supplies.ItemTemplateName = 'Supplies';
		Supplies.Quantity = ResHQ.GetRecruitSupplyCost();
		Cost.ResourceCosts.AddItem(Supplies);
		NoScalars.Length = 0;
		CostText = CostFields(XComHQ, Cost, NoScalars, 0);
	}

	Emit("SECTION|name=recruits|count=" $ Recruits.Length);
	foreach Recruits(Unit)
	{
		Country = Unit.GetCountryTemplate();
		S = "RECRUIT|id=" $ Unit.ObjectID;
		S $= "|name=" $ Esc(Unit.GetName(eNameType_Full));
		S $= "|country=" $ Esc(Country != none ? Country.DisplayName : "") $ "|country_t=" $ Unit.GetCountry();
		S $= CostText;
		S $= "|will=" $ int(Unit.GetMaxStat(eStat_Will));
		S $= "|hp=" $ int(Unit.GetMaxStat(eStat_HP));
		S $= "|aim=" $ int(Unit.GetCurrentStat(eStat_Offense));
		S $= "|mob=" $ int(Unit.GetCurrentStat(eStat_Mobility));
		S $= "|def=" $ int(Unit.GetCurrentStat(eStat_Defense));
		S $= "|dodge=" $ int(Unit.GetCurrentStat(eStat_Dodge));
		S $= "|hack=" $ int(Unit.GetCurrentStat(eStat_Hacking));
		S $= "|psi=" $ int(Unit.GetCurrentStat(eStat_PsiOffense));
		S $= "|comint=" $ Esc(Unit.GetCombatIntelligenceLabel());
		S $= "|comint_t=" $ GetEnum(Enum'ECombatIntelligence', Unit.ComInt);
		Emit(S);
	}
}

//---------------------------------------------------------------------------------------
// Scan sites: the geoscape entities of the scan-site bar at the bottom of UIStrategyMap.
// XComHQ.GetAvailableScanningSites returns these entities. GetAvailableScanningSites is read-only.
// It iterates the history and calls CanBeScanned / ShouldBeVisible / GetResistanceFaction.
// Regions are left out. Their contact and outpost scans are in REGION.
// Scan time and percentage are the scan button's.
// GetNumScanDaysRemaining is overridden by the supply drop.
// GetNumScanHoursRemaining and GetScanPercentComplete only read the scan fields and the
// GameTime state.
// Never called: anything that rolls or submits. Haven.GetScanIntelReward is one that rolls.
//---------------------------------------------------------------------------------------
function ExportScanSites(XComGameState_HeadquartersXCom XComHQ)
{
	local array<XComGameState_ScanningSite> Sites, Listed;
	local XComGameState_ScanningSite Site;

	Sites = XComHQ.GetAvailableScanningSites();
	foreach Sites(Site)
	{
		if (XComGameState_WorldRegion(Site) == none)
			Listed.AddItem(Site);
	}

	Emit("SECTION|name=scan_sites|count=" $ Listed.Length);
	foreach Listed(Site)
		ExportScanSite(Site);
}

function ExportScanSite(XComGameState_ScanningSite Site)
{
	local XComGameState_PointOfInterest POI;
	local XComGameState_ResourceCache Cache;
	local XComGameState_BlackMarket Market;
	local XComGameState_Haven Haven;
	local XComGameState_ResistanceFaction Faction;
	local X2PointOfInterestTemplate POITemplate;
	local string S;
	local int ScansLeft;
	local bool bScanFields;

	POI = XComGameState_PointOfInterest(Site);
	Cache = XComGameState_ResourceCache(Site);
	Market = XComGameState_BlackMarket(Site);
	Haven = XComGameState_Haven(Site);

	S = "SCAN_SITE|site_id=" $ Site.ObjectID $ "|kind=" $ SiteKind(Site);

	// Faction HQ of a faction XCOM has not met: the map shows an unknown faction icon only
	if (Haven != none)
	{
		Faction = Haven.GetResistanceFaction();
		if (Faction == none || !Faction.bMetXCom)
		{
			S $= (Faction != none ? "|faction_id=" $ Faction.ObjectID : "") $ "|known=0";
			Emit(S);
			return;
		}
	}

	S $= "|name=" $ Esc(Site.GetDisplayName());
	S $= ContinentFields(Site);
	bScanFields = true;

	if (POI != none)
	{
		POITemplate = POI.GetMyTemplate();
		S $= "|poi_t=" $ POI.GetMyTemplateName();
		S $= "|reward=" $ Esc(POI.GetRewardDescriptionString());
		S $= "|reward_t=" $ (POITemplate != none ? JoinNames(POITemplate.RewardTypes) : "");
		// Spoiler: the rolled amounts, shown only by the scan-complete popup (UIAlert)
		S $= "|reward_amount=" $ Esc(POI.GetRewardValuesString());
		// Spoiler: when it disappears unless the Avenger is there.
		// The despawn time is reset on every scan start.
		if (POITemplate != none && !POITemplate.bNeverExpires)
			S $= "|despawn_h=" $ HoursUntil(POI.DespawnTime);
	}
	else if (Cache != none)
	{
		// Tooltip: the total left. Each scan gives ResourcesToGiveNextScan (Update).
		S $= "|supplies=" $ (Cache.ResourcesRemainingInCache + Cache.ResourcesToGiveNextScan);
		S $= "|next_supplies=" $ Cache.ResourcesToGiveNextScan;
		ScansLeft = 1;
		if (Cache.ResourcesPerScan > 0)
			ScansLeft += (Cache.ResourcesRemainingInCache + Cache.ResourcesPerScan - 1) / Cache.ResourcesPerScan;
		S $= "|scans_done=" $ Cache.NumScansCompleted $ "|scans_total=" $ (Cache.NumScansCompleted + ScansLeft);
	}
	else if (Market != none)
	{
		// Open: no scan button, the Black Market icon. The state is in BLACK_MARKET.
		if (Market.bIsOpen)
		{
			S $= "|open=1";
			bScanFields = false;
		}
	}
	else if (Haven != none)
	{
		S $= "|faction_id=" $ Faction.ObjectID $ "|faction_t=" $ Faction.GetMyTemplateName();
		S $= "|mode=" $ Esc(Faction.GetResistanceModeLabel());
		S $= "|mode_t=" $ (Faction.GetMyTemplate() != none ? Faction.GetMyTemplate().ResistanceMode : '');
	}
	else
	{
		S $= "|class=" $ Site.Class.Name;
	}

	if (bScanFields)
		S $= ScanFields(Site);
	Emit(S);
}

// "|scan_h=..|scan_days=..|pct=..": the scan button's days, the hours behind them, the meter.
static function string ScanFields(XComGameState_ScanningSite Site)
{
	return "|scan_h=" $ Site.GetNumScanHoursRemaining()
		$ "|scan_days=" $ Site.GetNumScanDaysRemaining()
		$ "|pct=" $ Site.GetScanPercentComplete();
}

// Kind of a geoscape entity, for SCAN_SITE.kind and AVENGER.at_kind.
static function string SiteKind(XComGameState_GeoscapeEntity Entity)
{
	local XComGameState_Haven Haven;

	if (XComGameState_PointOfInterest(Entity) != none)
		return "poi";
	if (XComGameState_ResourceCache(Entity) != none)
		return "supply_drop";
	if (XComGameState_BlackMarket(Entity) != none)
		return "black_market";
	Haven = XComGameState_Haven(Entity);
	if (Haven != none)
		return (Haven.GetResistanceFaction() != none ? "faction_hq" : "haven");
	if (XComGameState_WorldRegion(Entity) != none)
		return "region";
	if (XComGameState_MissionSite(Entity) != none)
		return "mission";
	return "other";
}

// "|continent=..|continent_id=.." of the entity's continent, if any.
// If the entity has no continent, the continent of its region is used.
static function string ContinentFields(XComGameState_GeoscapeEntity Entity)
{
	local XComGameState_Continent Continent;
	local XComGameState_WorldRegion Region;

	Continent = Entity.GetContinent();
	if (Continent == none)
	{
		Region = Entity.GetWorldRegion();
		if (Region != none)
			Continent = Region.GetContinent();
	}
	if (Continent == none || Continent.GetMyTemplate() == none)
		return "";
	return "|continent=" $ Esc(Continent.GetMyTemplate().DisplayName) $ "|continent_id=" $ Continent.ObjectID;
}

//---------------------------------------------------------------------------------------
// Black Market (XComGameState_BlackMarket), read from its fields.
// Goods the player can look at are BM_BUY / BM_SELL. The player can look at goods when the
// market is open, or when the goods were seen before the market closed.
// Goods no screen has shown are BM_BUY_HIDDEN / BM_SELL_HIDDEN.
// These are spoiler records and are not counted.
// Goods are re-rolled at every month end, also while the market is hidden or closed
// (ResetBlackMarketGoods). At the same time bHasSeenNewGoods is cleared.
// Never called:
// - UpdateBuyPrices / GetItemPrice. They roll prices and change the state.
//   The sell screen calls UpdateBuyPrices / GetItemPrice when it opens.
// - UpdateTechRushItems. When the buy screen opens, it recomputes tech rush prices and submits.
// - RewardTemplate.IsRewardAvailableFn.
//---------------------------------------------------------------------------------------
function ExportBlackMarket(XComGameState_HeadquartersXCom XComHQ)
{
	local XComGameStateHistory History;
	local XComGameState_BlackMarket Market;
	local XComGameState_Item Item;
	local array<StateObjectReference> TradeItems;
	local array<string> Lines, OtherLines, PendingLines;
	local StateObjectReference Ref;
	local string S, Status, BuyRecord, SellRecord;
	local int i, Count, Price, ItemCost;
	local bool bVisible, bInterest;

	History = `XCOMHISTORY;
	Market = XComGameState_BlackMarket(History.GetSingleGameStateObjectForClass(class'XComGameState_BlackMarket', true));
	if (Market == none)
	{
		Emit("SECTION|name=black_market|count=0|status=missing");
		return;
	}

	if (Market.bForceClosed)
		Status = "closed";
	else if (Market.bIsOpen)
		Status = "open";
	else if (Market.bNeedsScan)
		Status = "needs_scan";
	else
		Status = "hidden";
	bVisible = Market.bIsOpen || Market.bHasSeenNewGoods;
	BuyRecord = bVisible ? "BM_BUY" : "BM_BUY_HIDDEN";
	SellRecord = bVisible ? "BM_SELL" : "BM_SELL_HIDDEN";

	// Goods on sale, in the screen's order. UIBlackMarket_Buy lists GetForSaleList as it is.
	for (i = 0; i < Market.ForSaleItems.Length; i++)
	{
		S = BuyRecord $ "|pos=" $ (i + 1) $ BuyItemFields(XComHQ, Market.ForSaleItems[i]);
		Lines.AddItem(S);
	}

	// Sell list as UIBlackMarket_Sell shows it: priced items still in the inventory.
	// The items the market is interested in come first (SortByInterest).
	// The rest follow in BuyPrices order.
	// The price is computed as in UIBlackMarket_SellItem.PopulateData.
	// BuyPricePercentIncrease is applied, and the price is capped at the item's supply cost.
	// Items the screen would price on opening get price_pending=1.
	TradeItems = XComHQ.GetTradingPostItems();
	for (i = 0; i < Market.BuyPrices.Length; i++)
	{
		if (TradeItems.Find('ObjectID', Market.BuyPrices[i].ItemRef.ObjectID) == INDEX_NONE)
			continue;
		Item = SellableItem(Market.BuyPrices[i].ItemRef);
		if (Item == none)
			continue;
		bInterest = Market.InterestTemplates.Find(Item.GetMyTemplateName()) != INDEX_NONE;
		Price = Market.BuyPrices[i].Price + Market.BuyPrices[i].Price * (Market.BuyPricePercentIncrease / 100.0f);
		ItemCost = class'UIUtilities_Strategy'.static.GetCostQuantity(Item.GetMyTemplate().Cost, 'Supplies');
		if (ItemCost > 0)
			Price = Min(Price, ItemCost);

		S = SellRecord $ SellItemFields(Item, bInterest) $ "|price=" $ Price;
		if (bInterest)
			Lines.AddItem(S);
		else
			OtherLines.AddItem(S);
	}
	foreach TradeItems(Ref)
	{
		if (Market.BuyPrices.Find('ItemRef', Ref) != INDEX_NONE)
			continue;
		Item = SellableItem(Ref);
		if (Item == none)
			continue;
		bInterest = Market.InterestTemplates.Find(Item.GetMyTemplateName()) != INDEX_NONE;
		PendingLines.AddItem(SellRecord $ SellItemFields(Item, bInterest) $ "|price_pending=1");
	}
	foreach OtherLines(S)
		Lines.AddItem(S);
	foreach PendingLines(S)
		Lines.AddItem(S);

	Count = bVisible ? Lines.Length : 0;
	Emit("SECTION|name=black_market|count=" $ Count);

	// Where the market is and its scan: the SCAN_SITE of kind black_market.
	// That SCAN_SITE is listed when the market needs a scan or is open (ShouldBeVisible).
	// Where the Avenger is: AVENGER.at_id
	S = "BLACK_MARKET|site_id=" $ Market.ObjectID $ "|state=" $ Status;
	if (Market.bIsOpen && !Market.bHasSeenNewGoods)
		S $= "|new_goods=1";
	if (Market.GoodsCostPercentDiscount > 0)
		S $= "|buy_discount_pct=" $ Market.GoodsCostPercentDiscount;
	if (Market.BuyPricePercentIncrease > 0)
		S $= "|sell_bonus_pct=" $ Market.BuyPricePercentIncrease;
	// Spoiler: the market shows up instead of the first POI spawned after OpeningTime
	if (Status == "hidden")
		S $= "|appear_h=" $ HoursUntil(Market.OpeningTime);
	Emit(S);

	foreach Lines(S)
		Emit(S);
}

// Returns the fields of one Black Market commodity: title, kind, price.
// The price comes from CostFields, with the same scalars and discount as
// UIBlackMarket_Buy.DisplayConfirmBuyDialog and XComHQ.CanAffordCommodity.
function string BuyItemFields(XComGameState_HeadquartersXCom XComHQ, Commodity Goods)
{
	local XComGameStateHistory History;
	local XComGameState_Reward Reward;
	local XComGameState_BaseObject Target;
	local XComGameState_Item Item;
	local XComGameState_Tech Tech;
	local XComGameState_Unit Unit;
	local name RewardName, TargetName;
	local string S, Kind;

	History = `XCOMHISTORY;
	Reward = XComGameState_Reward(History.GetGameStateForObjectID(Goods.RewardRef.ObjectID));
	if (Reward != none)
	{
		RewardName = Reward.GetMyTemplateName();
		Target = History.GetGameStateForObjectID(Reward.RewardObjectReference.ObjectID);
	}
	Item = XComGameState_Item(Target);
	Tech = XComGameState_Tech(Target);
	Unit = XComGameState_Unit(Target);

	if (RewardName == 'Reward_Item')
		Kind = "item";
	else if (RewardName == 'Reward_TechRush')
		Kind = "tech_rush";
	else if (RewardName == 'Reward_Scientist' || RewardName == 'Reward_Engineer' || RewardName == 'Reward_Soldier')
		Kind = "personnel";
	else if (RewardName == 'Reward_Supplies')
		Kind = "supplies";
	else if (RewardName == 'Reward_ChosenInformation')
		Kind = "chosen_info";
	else if (XComGameState_MissionSite(Target) != none)
		Kind = "mission";
	else
		Kind = "other";

	if (Item != none)
		TargetName = Item.GetMyTemplateName();
	else if (Tech != none)
		TargetName = Tech.GetMyTemplateName();
	else if (Unit != none)
		TargetName = Unit.GetMyTemplateName();

	S = "|name=" $ Esc(Goods.Title) $ "|kind=" $ Kind $ "|reward_t=" $ RewardName;
	if (TargetName != '')
		S $= "|target_t=" $ TargetName;
	if (Item != none)
		S $= "|qty=" $ Item.Quantity;
	S $= CostFields(XComHQ, Goods.Cost, Goods.CostScalars, Goods.DiscountPercent);
	// The buy screen drops tech rushes that can no longer be rushed when it opens
	if (Tech != none && (XComHQ.TechIsResearched(Tech.GetReference()) || !Tech.CanBeRushed()))
		S $= "|stale=1";
	S $= "|desc=" $ Esc(Goods.Desc);
	return S;
}

// An item of the trading post list the sell screen shows: still there, with a template.
static function XComGameState_Item SellableItem(StateObjectReference Ref)
{
	local XComGameState_Item Item;

	Item = XComGameState_Item(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
	if (Item == none || Item.GetMyTemplate() == none || Item.Quantity <= 0)
		return none;
	return Item;
}

static function string SellItemFields(XComGameState_Item Item, bool bInterest)
{
	local string S;

	S = "|item=" $ Esc(Item.GetMyTemplate().GetItemFriendlyName());
	S $= "|item_t=" $ Item.GetMyTemplateName();
	S $= "|qty=" $ Item.Quantity;
	if (bInterest)
		S $= "|interest=1";
	// The sale gives price x quantity / batch supplies (TradingPostTransaction)
	if (Item.GetMyTemplate().TradingPostBatchSize > 1)
		S $= "|batch=" $ Item.GetMyTemplate().TradingPostBatchSize;
	return S;
}

//---------------------------------------------------------------------------------------
// Resources (the Avenger HUD resource bar, plus cores and ability points)
//---------------------------------------------------------------------------------------
function ExportResources(XComGameState_HeadquartersXCom XComHQ)
{
	local XComGameState_HeadquartersResistance ResHQ;
	local string S;

	ResHQ = XComGameState_HeadquartersResistance(`XCOMHISTORY.GetSingleGameStateObjectForClass(class'XComGameState_HeadquartersResistance', true));

	Emit("SECTION|name=resources|count=1");

	S = "RESOURCES";
	S $= "|supplies=" $ XComHQ.GetSupplies();
	if (ResHQ != none)
		S $= "|monthly_supplies=" $ ResHQ.GetSuppliesReward();
	S $= "|intel=" $ XComHQ.GetIntel();
	S $= "|alloys=" $ XComHQ.GetAlienAlloys();
	S $= "|elerium=" $ XComHQ.GetEleriumDust();
	S $= "|elerium_cores=" $ XComHQ.GetEleriumCores();
	S $= "|ability_points=" $ XComHQ.GetAbilityPoints();
	S $= "|scientists=" $ XComHQ.GetNumberOfScientists();
	S $= "|engineers=" $ XComHQ.GetNumberOfEngineers();
	if (XComHQ.IsContactResearched())
		S $= "|contacts=" $ XComHQ.GetCurrentResContacts() $ "/" $ XComHQ.GetPossibleResContacts();
	S $= "|power=" $ XComHQ.GetPowerConsumed() $ "/" $ XComHQ.GetPowerProduced();
	S $= "|power_state=" $ GetEnum(Enum'EPowerState', XComHQ.PowerState);
	// HQ-wide flags set by research and facilities, read as plain fields
	S $= "|modular_weapons=" $ (XComHQ.bModularWeapons ? "1" : "0");
	S $= "|reuse_upgrades=" $ (XComHQ.bReuseUpgrades ? "1" : "0");
	S $= "|reuse_pcs=" $ (XComHQ.bReusePCS ? "1" : "0");
	S $= "|can_cure_traits=" $ (XComHQ.bCanCureNegativeTraits ? "1" : "0");
	Emit(S);
}

//---------------------------------------------------------------------------------------
// HQ inventory, using the same visibility filter as the Storage screen (UIInventory_Storage).
// The Storage screen hides unmodified infinite items, but they are usable in loadouts.
// Unmodified infinite items are exported with infinite=1.
//---------------------------------------------------------------------------------------
function ExportInventory(XComGameState_HeadquartersXCom XComHQ)
{
	local StateObjectReference ItemRef;
	local XComGameState_Item Item;
	local X2ItemTemplate ItemTemplate;
	local array<XComGameState_Item> Visible;
	local array<X2SoldierClassTemplate> Classes;
	local bool bInfinite;
	local string S;
	local int Ladder;

	GetBarracksClasses(XComHQ, Classes);

	foreach XComHQ.Inventory(ItemRef)
	{
		Item = XComGameState_Item(`XCOMHISTORY.GetGameStateForObjectID(ItemRef.ObjectID));
		if (Item == none || Item.GetMyTemplate() == none)
			continue;
		ItemTemplate = Item.GetMyTemplate();
		if (ItemTemplate.HideInInventory || !ItemTemplate.HasDisplayData())
			continue;
		if (XComHQ.IsTechResearched(ItemTemplate.HideIfResearched) || XComHQ.HasItemByName(ItemTemplate.HideIfPurchased))
			continue;
		Visible.AddItem(Item);
	}

	Emit("SECTION|name=inventory|count=" $ Visible.Length);

	foreach Visible(Item)
	{
		ItemTemplate = Item.GetMyTemplate();
		bInfinite = ItemTemplate.bInfiniteItem && !Item.HasBeenModified();

		S = "INV|item=" $ Esc(CleanItemName(ItemTemplate.GetItemFriendlyName(Item.ObjectID)));
		S $= "|item_t=" $ ItemTemplate.DataName;
		S $= "|qty=" $ (bInfinite ? "inf" : string(Item.Quantity));
		S $= "|cat=" $ ItemTemplate.ItemCat;
		if (X2WeaponTemplate(ItemTemplate) != none)
			S $= "|weapon_cat=" $ X2WeaponTemplate(ItemTemplate).WeaponCat;
		S $= "|tier=" $ ItemTemplate.Tier;
		if (bInfinite)
			S $= "|infinite=1";
		if (Item.HasBeenModified())
			S $= "|modified=1";
		Ladder = GetTLELadderLock(ItemTemplate);
		if (Ladder > 0)
			S $= "|tle_lock=" $ Ladder;
		// A stored weapon cannot be upgraded. Its slot count is what it would have once equipped
		// as a primary weapon, so only weapons whose default slot is the primary slot get it.
		S $= GetUpgradeFields(XComHQ, Item, X2WeaponTemplate(ItemTemplate) != none
			&& X2WeaponTemplate(ItemTemplate).InventorySlot == eInvSlot_PrimaryWeapon);
		S $= WeaponClassFields(X2WeaponTemplate(ItemTemplate), Classes);
		Emit(S);
	}
}

// Returns the distinct soldier classes of the barracks (captured soldiers are not crew).
static function GetBarracksClasses(XComGameState_HeadquartersXCom XComHQ, out array<X2SoldierClassTemplate> Classes)
{
	local array<XComGameState_Unit> Soldiers;
	local XComGameState_Unit Unit;
	local X2SoldierClassTemplate ClassTemplate;

	Classes.Length = 0;
	Soldiers = XComHQ.GetSoldiers();
	foreach Soldiers(Unit)
	{
		ClassTemplate = Unit.GetSoldierClassTemplate();
		if (ClassTemplate != none && Classes.Find(ClassTemplate) == INDEX_NONE)
			Classes.AddItem(ClassTemplate);
	}
}

// Returns "|classes=..|classes_t=.." for a primary or secondary weapon: the barracks classes the
// game lets equip it, by the class template's own IsWeaponAllowedByClass (only compares the
// template's slot and weapon category with AllowedWeapons). Both lists may be empty. Other items
// and weapons of other slots get "", because the check lets every class use them.
static function string WeaponClassFields(X2WeaponTemplate Weapon, array<X2SoldierClassTemplate> Classes)
{
	local X2SoldierClassTemplate ClassTemplate;
	local string Names, Templates;

	if (Weapon == none || (Weapon.InventorySlot != eInvSlot_PrimaryWeapon && Weapon.InventorySlot != eInvSlot_SecondaryWeapon))
		return "";
	foreach Classes(ClassTemplate)
	{
		if (!ClassTemplate.IsWeaponAllowedByClass(Weapon))
			continue;
		Names $= (Templates == "" ? "" : ",") $ Esc(ClassTemplate.DisplayName);
		Templates $= (Templates == "" ? "" : ",") $ ClassTemplate.DataName;
	}
	return "|classes=" $ Names $ "|classes_t=" $ Templates;
}

//---------------------------------------------------------------------------------------
// Soldiers
//---------------------------------------------------------------------------------------
function ExportSoldiers(XComGameState_HeadquartersXCom XComHQ)
{
	local array<XComGameState_Unit> Soldiers, Captives;
	local array<string> CaptiveFields;
	local XComGameState_Unit Unit;
	local StateObjectReference BondmateRef;
	local bool bTrainingCenter;
	local int i;

	Soldiers = XComHQ.GetSoldiers();
	GetCaptives(Captives, CaptiveFields);
	bTrainingCenter = XComHQ.HasFacilityByName('RecoveryCenter');
	Emit("SECTION|name=soldiers|count=" $ (Soldiers.Length + Captives.Length));

	BondSoldierIDs.Length = 0;
	BondMateIDs.Length = 0;
	foreach Soldiers(Unit)
	{
		if (!Unit.HasSoldierBond(BondmateRef))
			BondmateRef.ObjectID = 0;
		BondSoldierIDs.AddItem(Unit.ObjectID);
		BondMateIDs.AddItem(BondmateRef.ObjectID);
	}

	foreach Soldiers(Unit)
	{
		ExportSoldier(XComHQ, Unit, bTrainingCenter);
	}
	// Captured soldiers come after the barracks, with captured=1.
	// Captured soldiers are not crew any more (RemoveFromCrew).
	for (i = 0; i < Captives.Length; i++)
	{
		ExportSoldier(XComHQ, Captives[i], bTrainingCenter, CaptiveFields[i]);
	}
}

// Collects captured soldiers from three places:
// - soldiers held by the Chosen, from each Chosen's CapturedSoldiers;
// - soldiers held by ADVENT, from AlienHQ.CapturedSoldiers;
// - ADVENT captives already taken out of AlienHQ.CapturedSoldiers as the reward of a visible
//   mission (GenerateCapturedSoldierReward).
// Fields: captor is the Chosen name, empty for ADVENT. captor_t is the Chosen template, None for
// ADVENT. Other fields: captor_id, and the covert action or mission whose reward is this soldier.
function GetCaptives(out array<XComGameState_Unit> Captives, out array<string> Fields)
{
	local XComGameStateHistory History;
	local XComGameState_HeadquartersAlien AlienHQ;
	local XComGameState_AdventChosen Chosen;
	local XComGameState_MissionSite Mission;
	local XComGameState_Reward Reward;
	local XComGameState_Unit Unit;
	local StateObjectReference Ref;

	History = `XCOMHISTORY;
	Captives.Length = 0;
	Fields.Length = 0;
	foreach History.IterateByClassType(class'XComGameState_AdventChosen', Chosen)
	{
		foreach Chosen.CapturedSoldiers(Ref)
		{
			Unit = XComGameState_Unit(History.GetGameStateForObjectID(Ref.ObjectID));
			if (Unit == none || Captives.Find(Unit) != INDEX_NONE)
				continue;
			Captives.AddItem(Unit);
			Fields.AddItem("|captured=1|captor=" $ Esc(Chosen.GetChosenName()) $ "|captor_t=" $ Chosen.GetMyTemplateName()
				$ "|captor_id=" $ Chosen.ObjectID $ RescueFields(Unit.ObjectID));
		}
	}
	AlienHQ = XComGameState_HeadquartersAlien(History.GetSingleGameStateObjectForClass(class'XComGameState_HeadquartersAlien', true));
	if (AlienHQ != none)
	{
		foreach AlienHQ.CapturedSoldiers(Ref)
		{
			Unit = XComGameState_Unit(History.GetGameStateForObjectID(Ref.ObjectID));
			if (Unit == none || Captives.Find(Unit) != INDEX_NONE)
				continue;
			Captives.AddItem(Unit);
			Fields.AddItem("|captured=1|captor=|captor_t=None" $ RescueFields(Unit.ObjectID));
		}
	}
	foreach History.IterateByClassType(class'XComGameState_MissionSite', Mission)
	{
		if (!Mission.Available)
			continue;
		foreach Mission.Rewards(Ref)
		{
			Reward = XComGameState_Reward(History.GetGameStateForObjectID(Ref.ObjectID));
			if (Reward == none || Reward.GetMyTemplateName() != 'Reward_SoldierCaptured')
				continue;
			Unit = XComGameState_Unit(History.GetGameStateForObjectID(Reward.RewardObjectReference.ObjectID));
			if (Unit == none || !Unit.bCaptured || !Unit.IsSoldier() || Captives.Find(Unit) != INDEX_NONE)
				continue;
			Captives.AddItem(Unit);
			Fields.AddItem("|captured=1|captor=|captor_t=None" $ RescueFields(Unit.ObjectID));
		}
	}
}

// Returns fields for the covert action and the visible mission whose reward is this unit.
// The covert action is one that ExportCovertActions lists.
static function string RescueFields(int UnitID)
{
	local XComGameStateHistory History;
	local XComGameState_CovertAction Action;
	local XComGameState_ResistanceFaction Faction;
	local XComGameState_MissionSite Mission;
	local string S;
	local int NotChecked;

	History = `XCOMHISTORY;
	foreach History.IterateByClassType(class'XComGameState_CovertAction', Action)
	{
		Faction = Action.GetFaction();
		if (Faction == none || (Faction.CovertActions.Find('ObjectID', Action.ObjectID) == INDEX_NONE
			&& Faction.GoldenPathActions.Find('ObjectID', Action.ObjectID) == INDEX_NONE))
			continue;
		if (!Action.bStarted && !((Action.GetMyTemplate().bGoldenPath || Faction.bSeenFactionHQReveal)
			&& IsCovertActionDisplayed(Action, Faction, NotChecked)))
			continue;
		if (HasRewardUnit(Action.RewardRefs, UnitID))
		{
			S $= "|rescue_action_id=" $ Action.ObjectID;
			break;
		}
	}
	foreach History.IterateByClassType(class'XComGameState_MissionSite', Mission)
	{
		if (Mission.Available && HasRewardUnit(Mission.Rewards, UnitID))
		{
			S $= "|rescue_mission_id=" $ Mission.ObjectID;
			break;
		}
	}
	return S;
}

static function bool HasRewardUnit(array<StateObjectReference> RewardRefs, int UnitID)
{
	local XComGameState_Reward Reward;
	local StateObjectReference Ref;

	foreach RewardRefs(Ref)
	{
		Reward = XComGameState_Reward(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
		if (Reward != none && Reward.RewardObjectReference.ObjectID == UnitID)
			return true;
	}
	return false;
}

function ExportSoldier(XComGameState_HeadquartersXCom XComHQ, XComGameState_Unit Unit, bool bTrainingCenter, optional string CaptiveFields)
{
	local X2SoldierClassTemplate ClassTemplate;
	local array<XComGameState_Item> UtilityItems;
	local array<SoldierClassAbilityType> Earned;
	local string S, Status, TimeLabel, TimeValue, ClassName;
	local name ClassTemplateName;
	local int Rank;

	Earned = Unit.GetEarnedSoldierAbilities();
	ClassTemplate = Unit.GetSoldierClassTemplate();
	ClassTemplateName = Unit.GetSoldierClassTemplateName();
	ClassName = (ClassTemplate != none) ? ClassTemplate.DisplayName : "";
	Rank = Unit.GetRank();

	class'UIUtilities_Strategy'.static.GetPersonnelStatusSeparate(Unit, Status, TimeLabel, TimeValue, -1, true);

	S = "SOLDIER|id=" $ Unit.ObjectID;
	S $= "|name=" $ Esc(Unit.GetName(eNameType_Full));
	S $= "|nick=" $ Esc(Unit.GetNickName(true));
	S $= "|rank=" $ Esc(class'X2ExperienceConfig'.static.GetRankName(Rank, ClassTemplateName));
	S $= "|rank_n=" $ Rank;
	S $= "|class=" $ Esc(ClassName);
	S $= "|class_t=" $ ClassTemplateName;
	S $= "|char_t=" $ Unit.GetMyTemplateName();
	S $= "|status=" $ Esc(Status);
	S $= "|status_n=" $ Esc(TimeValue);
	S $= "|status_unit=" $ Esc(TimeLabel);
	S $= "|hq_status=" $ GetEnum(Enum'ESoldierStatus', Unit.GetStatus());
	// The game's own check, as UIPersonnel_SquadSelect uses it with default arguments.
	// It already allows psi training, injured SPARKs (bIgnoreInjuries), boosted recovery and the
	// lightly-wounded order. Captured soldiers get no value: the game checks bCaptured separately.
	if (CaptiveFields == "")
		S $= "|can_deploy=" $ (Unit.CanGoOnMission() ? "1" : "0");
	S $= "|mental=" $ Esc(Unit.GetMentalStateLabel());
	S $= "|mental_t=" $ GetEnum(Enum'EMentalState', Unit.GetMentalState());
	S $= "|will=" $ int(Unit.GetCurrentStat(eStat_Will)) $ "/" $ int(Unit.GetMaxStat(eStat_Will));
	S $= "|hp=" $ int(Unit.GetCurrentStat(eStat_HP)) $ "/" $ int(Unit.GetMaxStat(eStat_HP));
	S $= "|aim=" $ int(Unit.GetCurrentStat(eStat_Offense));
	S $= "|mob=" $ int(Unit.GetCurrentStat(eStat_Mobility));
	S $= "|def=" $ int(Unit.GetCurrentStat(eStat_Defense));
	S $= "|dodge=" $ int(Unit.GetCurrentStat(eStat_Dodge));
	S $= "|hack=" $ int(Unit.GetCurrentStat(eStat_Hacking));
	S $= "|psi=" $ int(Unit.GetCurrentStat(eStat_PsiOffense));
	S $= "|armor=" $ int(Unit.GetCurrentStat(eStat_ArmorMitigation));
	S $= UIStatBonusFields(Unit);
	// Reads XComHQ.Squad itself, not the native IsUnitInSquad. After the after-action screen,
	// IsUnitInSquad still reported a wounded soldier whom RemoveInvalidSoldiersFromSquad had
	// taken out of Squad.
	S $= "|in_squad=" $ (XComHQ.Squad.Find('ObjectID', Unit.ObjectID) != INDEX_NONE ? "1" : "0");
	// Loadout slots as UIArmory_Loadout draws them. Items of size 0 (the XPad) sit in the
	// utility slot but take no space, so they are not counted as used.
	UtilityItems = Unit.GetAllItemsInSlot(eInvSlot_Utility, , , true);
	S $= "|util_slots=" $ int(Unit.GetCurrentStat(eStat_UtilityItems));
	S $= "|util_used=" $ UtilityItems.Length;
	if (Unit.HasGrenadePocket())
		S $= "|grenade_slot=1";
	if (Unit.HasAmmoPocket())
		S $= "|ammo_slot=1";
	if (Unit.HasHeavyWeapon())
		S $= "|heavy_slot=1";
	S $= "|pcs_slots=" $ int(Unit.GetCurrentStat(eStat_CombatSims));
	// As in the soldier header (UISoldierHeader.ShowExtendedData). The header has no combat
	// intelligence or AP for units without the will system. The header shows base-class AP as
	// "??" until the Training Center is built.
	if (Unit.UsesWillSystem())
	{
		S $= "|comint=" $ Esc(Unit.GetCombatIntelligenceLabel());
		S $= "|comint_t=" $ GetEnum(Enum'ECombatIntelligence', Unit.ComInt);
		S $= ((Unit.IsResistanceHero() || bTrainingCenter) ? "|ap=" : "|ap_hidden=") $ Unit.AbilityPoints;
	}
	// The promotion icon (ShowPromoteIcon) shows when either of these is set
	if (ClassTemplate != none && Unit.CanRankUpSoldier())
		S $= "|can_rank_up=1";
	if (HasPerksToAssign(Unit, Earned))
		S $= "|perk_available=1";
	// The soldier header shows GetNumKills, the units killed. Promotion compares GetTotalNumKills
	// with the next rank's required kills (CanRankUpSoldier). The total adds assists, bonus kills,
	// covert action kills and the kills of the starting rank. Both only read the unit and config.
	S $= "|kills=" $ Unit.GetNumKills();
	if (ClassTemplate != none)
	{
		S $= "|rank_kills=" $ Unit.GetTotalNumKills();
		if (Rank + 1 < `GET_MAX_RANK)
			S $= "|rank_kills_next=" $ class'X2ExperienceConfig'.static.GetRequiredKills(Rank + 1);
	}
	S $= WillRecoveryFields(XComHQ, Unit);
	S $= CaptiveFields;
	Emit(S);

	ExportSoldierBonds(Unit);
	ExportSoldierCohesion(Unit);
	ExportSoldierAbilities(Unit, Earned);
	ExportSoldierPerks(XComHQ, Unit, Earned, bTrainingCenter);
	ExportPsiTraining(XComHQ, Unit, Earned);
	ExportSoldierTraits(Unit);
	ExportSoldierItems(XComHQ, Unit);
}

// Returns "|will_rec_h=N" while a will recovery project for the unit makes progress: hours until
// it completes and sets will to the maximum. GetCurrentNumHoursRemaining only reads the stored
// completion date and work rate. Not GetProjectedNumHoursRemaining: it recalculates the rate.
static function string WillRecoveryFields(XComGameState_HeadquartersXCom XComHQ, XComGameState_Unit Unit)
{
	local XComGameState_HeadquartersProjectRecoverWill Proj;
	local StateObjectReference Ref;

	foreach XComHQ.Projects(Ref)
	{
		Proj = XComGameState_HeadquartersProjectRecoverWill(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
		if (Proj != none && Proj.ProjectFocus.ObjectID == Unit.ObjectID && Proj.MakingProgress())
			return "|will_rec_h=" $ Max(Proj.GetCurrentNumHoursRemaining(), 0);
	}
	return "";
}

// Returns the <stat>_abil and <stat>_gear fields, each only when not 0.
// The soldier header (UISoldierHeader.PopulateData) shows each stat as current value plus the
// abilities' UI markup, then "+N" from equipment.
// <stat>_abil is the abilities' part (GetUIStatFromAbilities). <stat>_gear is the equipment part
// (GetUIStatFromInventory). Both functions only read templates and states.
// Psi is only shown for Psi Operatives. The header has no defense.
static function string UIStatBonusFields(XComGameState_Unit Unit)
{
	local array<ECharStatType> Stats;
	local array<string> Keys;
	local string S;
	local int i, Value;

	Stats.AddItem(eStat_Will);             Keys.AddItem("will");
	Stats.AddItem(eStat_Offense);          Keys.AddItem("aim");
	Stats.AddItem(eStat_HP);               Keys.AddItem("hp");
	Stats.AddItem(eStat_Mobility);         Keys.AddItem("mob");
	Stats.AddItem(eStat_Hacking);          Keys.AddItem("hack");
	Stats.AddItem(eStat_ArmorMitigation);  Keys.AddItem("armor");
	Stats.AddItem(eStat_Dodge);            Keys.AddItem("dodge");
	if (Unit.IsPsiOperative())
	{
		Stats.AddItem(eStat_PsiOffense);   Keys.AddItem("psi");
	}

	for (i = 0; i < Stats.Length; i++)
	{
		Value = Unit.GetUIStatFromAbilities(Stats[i]);
		if (Value != 0)
			S $= "|" $ Keys[i] $ "_abil=" $ Value;
		Value = Unit.GetUIStatFromInventory(Stats[i]);
		if (Value != 0)
			S $= "|" $ Keys[i] $ "_gear=" $ Value;
	}
	return S;
}

// Same check as XComGameState_Unit.HasAvailablePerksToAssign. Its native HasSoldierAbility
// call is replaced by a lookup in the earned soldier abilities.
static function bool HasPerksToAssign(XComGameState_Unit Unit, array<SoldierClassAbilityType> Earned)
{
	local array<SoldierClassAbilityType> RankAbilities;
	local name ClassName;
	local int Rank, i;

	Rank = Unit.GetRank();
	ClassName = Unit.GetSoldierClassTemplateName();
	if (Rank == 0 || Rank > Unit.AbilityTree.Length || ClassName == '' || ClassName == 'PsiOperative')
		return false;
	// Heroes may skip a rank's pick. Then the result depends on whether they can still pay for one.
	if (Unit.IsResistanceHero() && Rank > 1
		&& class'X2StrategyGameRulesetDataStructures'.default.AbilityPointCosts[Rank - 1] > Unit.AbilityPoints)
		return false;

	RankAbilities = Unit.AbilityTree[Rank - 1].Abilities;
	for (i = 0; i < RankAbilities.Length; i++)
	{
		if (Earned.Find('AbilityName', RankAbilities[i].AbilityName) != INDEX_NONE)
			return false;
	}
	return true;
}

// Writes the promotion tree cells not learned yet, with their AP price and purchase check.
// The price and the check follow UIArmory_PromotionHero (GetAbilityPointCost, CanPurchaseAbility).
// The tree was rolled when the soldier became a squaddie. The tree is only read here.
// "Learned" is a lookup in the earned abilities instead of the native HasSoldierAbility.
// Cells no promotion screen shows go to:
// - S_PERK_HIDDEN when the class config fixes them;
// - S_PERK_ROLLED (spoiler) when they were rolled.
// A rolled cell is one of these:
// - a RandomDeckName slot (hero XCOM row);
// - an ability that differs from the configured slot;
// - a cell past the configured slots: the Training Center abilities that
//   RollForTrainingCenterAbilities appends.
// Visible rolled cells stay S_PERK with rolled=1.
// Psi Operatives learn in the Psi Lab without AP and are skipped.
function ExportSoldierPerks(XComGameState_HeadquartersXCom XComHQ, XComGameState_Unit Unit, array<SoldierClassAbilityType> Earned, bool bTrainingCenter)
{
	local X2AbilityTemplateManager AbilityMgr;
	local X2SoldierClassTemplate ClassTemplate;
	local X2AbilityTemplate Template, PrereqTemplate;
	local array<SoldierClassAbilityType> RankAbilities;
	local array<SoldierClassAbilitySlot> Slots;
	local name AbilityName, Prereq, Excluded;
	local string S, Prereqs, PrereqsT;
	local int Rank, NumRanks, Branch, Cost, AP;
	local bool bHero, bCanUseAP, bFreePick, bPowerful, bReached, bVisible, bCanBuy, bRolled;

	ClassTemplate = Unit.GetSoldierClassTemplate();
	if (Unit.GetSoldierClassTemplateName() == 'PsiOperative' || ClassTemplate == none)
		return;

	AbilityMgr = class'X2AbilityTemplateManager'.static.GetAbilityTemplateManager();
	bHero = Unit.IsResistanceHero();
	// Base-class soldiers spend AP in the Training Center.
	// The Training Center lists only classes with AWC abilities.
	bCanUseAP = bHero || (bTrainingCenter && Unit.GetSoldierClassTemplate().bAllowAWCAbilities);
	AP = Unit.AbilityPoints + XComHQ.GetAbilityPoints();
	NumRanks = Min(Unit.AbilityTree.Length, `GET_MAX_RANK - 1);

	for (Rank = 0; Rank < NumRanks; Rank++)
	{
		RankAbilities = Unit.AbilityTree[Rank].Abilities;
		// The configured slots of this rank. GetAbilitySlots only returns a config array.
		// The range check avoids the RedScreen of GetAbilitySlots.
		Slots.Length = 0;
		if (Rank < ClassTemplate.GetMaxConfiguredRank())
			Slots = ClassTemplate.GetAbilitySlots(Rank);
		bReached = Rank < Unit.GetRank();
		// HasPurchasedPerkAtRank(Rank, 2): nothing taken from the first two branches yet
		bFreePick = !bHero;
		for (Branch = 0; Branch < Min(2, RankAbilities.Length); Branch++)
		{
			if (Earned.Find('AbilityName', RankAbilities[Branch].AbilityName) != INDEX_NONE)
				bFreePick = false;
		}

		for (Branch = 0; Branch < RankAbilities.Length; Branch++)
		{
			AbilityName = RankAbilities[Branch].AbilityName;
			Template = AbilityMgr.FindAbilityTemplate(AbilityName);
			// Empty cells are not drawn at all
			if (Template == none || Earned.Find('AbilityName', AbilityName) != INDEX_NONE)
				continue;

			bPowerful = class'X2StrategyGameRulesetDataStructures'.default.PowerfulAbilities.Find(AbilityName) != INDEX_NONE;
			if (bFreePick && Branch < 2)
				Cost = 0;
			else if ((bPowerful && (bHero || Branch >= 2)) || (bHero && Rank >= 6 && Branch < 3))
				Cost = class'X2StrategyGameRulesetDataStructures'.default.PowerfulAbilityPointCost;
			else
				Cost = class'X2StrategyGameRulesetDataStructures'.default.AbilityPointCosts[Rank];

			Prereqs = "";
			PrereqsT = "";
			foreach Template.PrerequisiteAbilities(Prereq)
			{
				// The Highlander (issue #128) reads a "NOT_X" prerequisite as "must not have X"
				// (UIArmory_PromotionHero.MutuallyExclusivePrefix, case-insensitive). Such an entry
				// is missing while X is learned; prereq then names X and prereq_t keeps "NOT_X".
				if (Caps(Left(string(Prereq), 4)) == "NOT_")
				{
					Excluded = name(Mid(string(Prereq), 4));
					if (Earned.Find('AbilityName', Excluded) == INDEX_NONE)
						continue;
					PrereqTemplate = AbilityMgr.FindAbilityTemplate(Excluded);
					Prereqs $= (PrereqsT == "" ? "" : ",") $ Esc(PrereqTemplate != none ? PrereqTemplate.LocFriendlyName : "");
					PrereqsT $= (PrereqsT == "" ? "" : ",") $ Prereq;
					continue;
				}
				if (Earned.Find('AbilityName', Prereq) != INDEX_NONE)
					continue;
				PrereqTemplate = AbilityMgr.FindAbilityTemplate(Prereq);
				Prereqs $= (PrereqsT == "" ? "" : ",") $ Esc(PrereqTemplate != none ? PrereqTemplate.LocFriendlyName : "");
				PrereqsT $= (PrereqsT == "" ? "" : ",") $ Prereq;
			}

			// The barracks screen shows branches 0-1 of reached ranks.
			// The hero / Training Center screen shows up to 4 branches of reached ranks.
			bVisible = bReached && Branch < 4 && (Branch < 2 || bCanUseAP);
			bCanBuy = bReached && Cost <= AP && PrereqsT == "" && (bCanUseAP || (Branch < 2 && Cost == 0));

			bRolled = Branch >= Slots.Length;
			if (!bRolled)
				bRolled = Slots[Branch].RandomDeckName != '' || Slots[Branch].AbilityType.AbilityName != AbilityName;

			if (bVisible)
				S = "S_PERK";
			else
				S = (bRolled ? "S_PERK_ROLLED" : "S_PERK_HIDDEN");
			S $= "|id=" $ Unit.ObjectID;
			S $= "|rank_n=" $ (Rank + 1) $ "|branch=" $ Branch;
			S $= "|abil=" $ Esc(Template.LocFriendlyName) $ "|abil_t=" $ AbilityName;
			S $= "|ap_cost=" $ Cost $ "|can_buy=" $ (bCanBuy ? "1" : "0");
			if (PrereqsT != "")
				S $= "|prereq=" $ Prereqs $ "|prereq_t=" $ PrereqsT;
			if (bVisible && bRolled)
				S $= "|rolled=1";
			Emit(S);
		}
	}
}

// Writes Psi Lab training records.
// S_PSI_TRAIN: the soldier's training project.
// S_PSI_TRAIN also covers a rookie becoming a Psi Operative.
// S_PSI_NEXT: the abilities UIChoosePsiAbility.GetAbilities offers next. These are the first
// MaxAbilitiesDisplayed (3) not-learned entries of the order rolled at squaddie (PsiAbilities).
// When an entry's prerequisite is missing, the prerequisite is offered instead. While a project
// runs, the offers are listed as if the project's ability were learned (after_training=1).
// "Learned" is a lookup in the earned abilities instead of the native HasSoldierAbility.
// pos is the screen's order. ConvertAbilitiesToCommodities sorts the offers with
// SortAbilitiesByRank. SortPsiOffers is a copy of SortAbilitiesByRank.
// S_PSI_HIDDEN (spoiler): the rest of the order, unsorted. These entries are not learned and not
// offered, and no screen shows them.
// Hours: UIChoosePsiAbility.GetAbilityOrderDays for a new project.
function ExportPsiTraining(XComGameState_HeadquartersXCom XComHQ, XComGameState_Unit Unit, array<SoldierClassAbilityType> Earned)
{
	local XComGameState_HeadquartersProjectPsiTraining Proj;
	local X2AbilityTemplateManager AbilityMgr;
	local X2AbilityTemplate Template;
	local SCATProgression Prog;
	local SoldierClassAbilityType Ability;
	local array<name> Known, Offered;
	local array<XSE_PsiOffer> Offers;
	local XSE_PsiOffer Offer;
	local name AbilityName, Prereq;
	local string S;
	local int i, Pos, Rank, Rate, Hours;
	local bool bAfter, bAdd;

	Proj = XComHQ.GetPsiTrainingProject(Unit.GetReference());
	AbilityMgr = class'X2AbilityTemplateManager'.static.GetAbilityTemplateManager();
	if (Proj != none)
	{
		AbilityName = '';
		if (Proj.iAbilityRank >= 0 && Proj.iAbilityRank < Unit.AbilityTree.Length
			&& Proj.iAbilityBranch >= 0 && Proj.iAbilityBranch < Unit.AbilityTree[Proj.iAbilityRank].Abilities.Length)
			AbilityName = Unit.AbilityTree[Proj.iAbilityRank].Abilities[Proj.iAbilityBranch].AbilityName;
		Template = AbilityName != '' ? AbilityMgr.FindAbilityTemplate(AbilityName) : none;
		S = "S_PSI_TRAIN|id=" $ Unit.ObjectID;
		S $= "|abil=" $ Esc(Template != none ? Template.LocFriendlyName : "") $ "|abil_t=" $ AbilityName;
		if (AbilityName != '')
			S $= "|rank_n=" $ (Proj.iAbilityRank + 1) $ "|branch=" $ Proj.iAbilityBranch;
		S $= ProjectTimeFields(Proj);
		Emit(S);
	}
	if (Unit.GetSoldierClassTemplateName() != 'PsiOperative')
		return;

	foreach Earned(Ability)
		Known.AddItem(Ability.AbilityName);
	Rank = Unit.GetRank();
	// A force-paused project is the only choice the screen offers (to resume)
	if (Proj != none && Proj.bForcePaused)
	{
		if (AbilityName != '')
		{
			S = "S_PSI_NEXT|id=" $ Unit.ObjectID $ "|pos=1";
			S $= "|abil=" $ Esc(Template != none ? Template.LocFriendlyName : "") $ "|abil_t=" $ AbilityName;
			S $= "|rank_n=" $ (Proj.iAbilityRank + 1) $ "|branch=" $ Proj.iAbilityBranch $ "|resume=1";
			S $= HoursFields(Proj.GetProjectedNumHoursRemaining(), false);
			Emit(S);
		}
		return;
	}
	if (Proj != none && AbilityName != '')
	{
		bAfter = true;
		Known.AddItem(AbilityName);
		Rank = Min(Rank + 1, `GET_MAX_RANK);   // every training ends with a rank-up
	}

	Rate = XComHQ.PsiTrainingRate / XComHQ.XComHeadquarters_DefaultPsiTrainingWorkPerHour;
	if (Rate < 1)
		Rate = 1;
	Pos = 0;
	for (i = 0; i < Unit.PsiAbilities.Length; i++)
	{
		Prog = Unit.PsiAbilities[i];
		if (Prog.iRank < 0 || Prog.iRank >= Unit.AbilityTree.Length || Prog.iBranch < 0
			|| Prog.iBranch >= Unit.AbilityTree[Prog.iRank].Abilities.Length)
			continue;
		AbilityName = Unit.AbilityTree[Prog.iRank].Abilities[Prog.iBranch].AbilityName;
		if (AbilityName == '' || Known.Find(AbilityName) != INDEX_NONE || Offered.Find(AbilityName) != INDEX_NONE)
			continue;
		Template = AbilityMgr.FindAbilityTemplate(AbilityName);
		if (Template == none)
			continue;
		bAdd = true;
		// Past the three on screen the rest is listed in its own order, without substitutes
		foreach Template.PrerequisiteAbilities(Prereq)
		{
			if (Pos < 3 && Known.Find(Prereq) == INDEX_NONE)
			{
				AbilityName = Prereq;
				Template = AbilityMgr.FindAbilityTemplate(Prereq);
				Prog = Unit.GetSCATProgressionForAbility(Prereq);
				bAdd = Offered.Find(Prereq) == INDEX_NONE;
				break;
			}
		}
		if (!bAdd)
			continue;
		Offered.AddItem(AbilityName);
		Pos++;
		Hours = (XComHQ.GetPsiTrainingDays() + Round(XComHQ.GetPsiTrainingScalar() * float(Max(Prog.iRank - Rank, 0)))) * (24 / Rate);
		S = "|abil=" $ Esc(Template != none ? Template.LocFriendlyName : "") $ "|abil_t=" $ AbilityName;
		S $= "|rank_n=" $ (Prog.iRank + 1) $ "|branch=" $ Prog.iBranch;
		S $= HoursFields(Hours, false);
		if (bAfter)
			S $= "|after_training=1";
		if (Pos <= 3)
		{
			Offer.iRank = Prog.iRank;
			Offer.iBranch = Prog.iBranch;
			Offer.Fields = S;
			Offers.AddItem(Offer);
		}
		else
		{
			if (Offers.Length > 0)
				EmitPsiOffers(Unit, Offers);
			Emit("S_PSI_HIDDEN|id=" $ Unit.ObjectID $ "|pos=" $ Pos $ S);
		}
	}
	if (Offers.Length > 0)
		EmitPsiOffers(Unit, Offers);
}

// Writes the offers in the screen's order and empties the list.
function EmitPsiOffers(XComGameState_Unit Unit, out array<XSE_PsiOffer> Offers)
{
	local int i;

	Offers.Sort(SortPsiOffers);
	for (i = 0; i < Offers.Length; i++)
		Emit("S_PSI_NEXT|id=" $ Unit.ObjectID $ "|pos=" $ (i + 1) $ Offers[i].Fields);
	Offers.Length = 0;
}

// Copy of UIChoosePsiAbility.SortAbilitiesByRank, so the same engine sort gives the same order
// as the screen. The copy includes the original's comparison of a rank with a branch.
function int SortPsiOffers(XSE_PsiOffer A, XSE_PsiOffer B)
{
	if (A.iRank < B.iRank)
	{
		return 1;
	}
	else if (A.iRank > B.iBranch)
	{
		return -1;
	}
	else
	{
		return 0;
	}
}

function ExportSoldierBonds(XComGameState_Unit Unit)
{
	local StateObjectReference BondmateRef;
	local SoldierBond BondData;
	local XComGameState_Unit Bondmate;

	if (Unit.HasSoldierBond(BondmateRef, BondData))
	{
		Bondmate = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(BondmateRef.ObjectID));
		Emit("S_BOND|id=" $ Unit.ObjectID $ "|mate_id=" $ BondmateRef.ObjectID
			$ "|mate=" $ Esc(Bondmate != none ? Bondmate.GetName(eNameType_Full) : "")
			$ "|level=" $ BondData.BondLevel);
	}

	BondmateRef.ObjectID = 0;
	if (Unit.HasSoldierBondAvailable(BondmateRef, BondData))
	{
		Bondmate = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(BondmateRef.ObjectID));
		Emit("S_BOND_AVAIL|id=" $ Unit.ObjectID $ "|mate_id=" $ BondmateRef.ObjectID
			$ "|mate=" $ Esc(Bondmate != none ? Bondmate.GetName(eNameType_Full) : "")
			$ "|next_level=" $ (BondData.BondLevel + 1));
	}
}

// Writes bond progress for each pair of soldiers in this export. Each pair is written once,
// under the lower id.
// AllSoldierBonds holds the same Cohesion / BondLevel on both sides. See ModifySoldierCohesion
// and SetBondLevel.
// A bonded soldier gains cohesion only with the bondmate (AdjustSoldierBonds). So for a bonded
// soldier, only the pair with the bondmate is written. Other pairs are written only when there
// is cohesion or a bond can be formed.
// ready is the check behind the bond screen's "Create Bond" button.
function ExportSoldierCohesion(XComGameState_Unit Unit)
{
	local array<int> Thresholds;
	local SoldierBond Bond;
	local XComGameState_Unit Mate;
	local string S;
	local int Index, MateIndex, MyMate, NextLevel;
	local bool bReady;

	Index = BondSoldierIDs.Find(Unit.ObjectID);
	if (Index == INDEX_NONE)
		return;
	MyMate = BondMateIDs[Index];
	Thresholds = class'X2StrategyGameRulesetDataStructures'.default.CohesionThresholds;

	foreach Unit.AllSoldierBonds(Bond)
	{
		MateIndex = BondSoldierIDs.Find(Bond.Bondmate.ObjectID);
		if (MateIndex == INDEX_NONE || Bond.Bondmate.ObjectID <= Unit.ObjectID)
			continue;
		if ((MyMate != 0 || BondMateIDs[MateIndex] != 0) && MyMate != Bond.Bondmate.ObjectID)
			continue;
		Mate = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Bond.Bondmate.ObjectID));
		if (Mate == none)
			continue;

		NextLevel = Bond.BondLevel + 1;
		bReady = class'X2StrategyGameRulesetDataStructures'.static.CanHaveBondAtLevel(Unit, Mate, NextLevel);
		if (MyMate == 0 && Bond.Cohesion <= 0 && !bReady)
			continue;

		S = "S_COHESION|id=" $ Unit.ObjectID $ "|mate_id=" $ Mate.ObjectID;
		S $= "|mate=" $ Esc(Mate.GetName(eNameType_Full));
		S $= "|level=" $ Bond.BondLevel;
		S $= "|cohesion=" $ Bond.Cohesion;
		if (NextLevel < Thresholds.Length)
			S $= "|threshold=" $ Thresholds[NextLevel];
		S $= "|compat=" $ Bond.Compatibility;
		S $= "|compat_label=" $ Esc(class'X2StrategyGameRulesetDataStructures'.static.GetSoldierCompatibilityLabel(Bond.Compatibility));
		if (bReady)
			S $= "|ready=1";
		Emit(S);
	}
}

function ExportSoldierAbilities(XComGameState_Unit Unit, array<SoldierClassAbilityType> Earned)
{
	local SoldierClassAbilityType Ability;
	local X2AbilityTemplateManager AbilityMgr;
	local X2AbilityTemplate AbilityTemplate;

	AbilityMgr = class'X2AbilityTemplateManager'.static.GetAbilityTemplateManager();

	foreach Earned(Ability)
	{
		AbilityTemplate = AbilityMgr.FindAbilityTemplate(Ability.AbilityName);
		Emit("S_ABIL|id=" $ Unit.ObjectID
			$ "|abil=" $ Esc(AbilityTemplate != none ? AbilityTemplate.LocFriendlyName : "")
			$ "|abil_t=" $ Ability.AbilityName);
	}
}

// Writes AcquiredTraits as the armory trait list shows them
// (UIUtilities_Strategy.PopulateAbilitySummary_Traits). Then writes PendingTraits that are not
// acquired yet, as S_TRAIT_PENDING.
function ExportSoldierTraits(XComGameState_Unit Unit)
{
	local X2EventListenerTemplateManager TraitMgr;
	local X2TraitTemplate Trait;
	local array<name> Pending;
	local name TraitName;
	local string S;
	local int i;

	TraitMgr = class'X2EventListenerTemplateManager'.static.GetEventListenerTemplateManager();

	foreach Unit.AcquiredTraits(TraitName)
	{
		Trait = X2TraitTemplate(TraitMgr.FindEventListenerTemplate(TraitName));
		if (Trait == none)
			continue;
		S = "S_TRAIT|id=" $ Unit.ObjectID;
		S $= "|trait=" $ Esc(Trait.TraitFriendlyName);
		S $= "|trait_t=" $ TraitName;
		if (Trait.bPositiveTrait)
			S $= "|positive=1";
		i = Unit.NegativeTraits.Find('TraitName', TraitName);
		if (i != INDEX_NONE)
			S $= "|perfect_missions=" $ Unit.NegativeTraits[i].PerfectMissionsCompleted;
		S $= "|desc=" $ Esc(Trait.TraitDescription);
		Emit(S);
	}

	// RollForNegativeTrait draws from these first. The game never clears the list.
	foreach Unit.PendingTraits(TraitName)
	{
		if (Unit.AcquiredTraits.Find(TraitName) != INDEX_NONE || Pending.Find(TraitName) != INDEX_NONE)
			continue;
		Pending.AddItem(TraitName);
		Trait = X2TraitTemplate(TraitMgr.FindEventListenerTemplate(TraitName));
		if (Trait == none)
			continue;
		// A record of its own, so a reader that drops spoilers drops the whole line
		Emit("S_TRAIT_PENDING|id=" $ Unit.ObjectID
			$ "|trait=" $ Esc(Trait.TraitFriendlyName)
			$ "|trait_t=" $ TraitName
			$ (Trait.bPositiveTrait ? "|positive=1" : "")
			$ "|desc=" $ Esc(Trait.TraitDescription));
	}
}

function ExportSoldierItems(XComGameState_HeadquartersXCom XComHQ, XComGameState_Unit Unit)
{
	local array<XComGameState_Item> Items;
	local XComGameState_Item Item;
	local X2ItemTemplate ItemTemplate;
	local string S;

	Items = Unit.GetAllInventoryItems(, false);

	foreach Items(Item)
	{
		ItemTemplate = Item.GetMyTemplate();
		if (ItemTemplate == none)
			continue;

		S = "S_ITEM|id=" $ Unit.ObjectID;
		S $= "|slot=" $ GetEnum(Enum'EInventorySlot', Item.InventorySlot);
		S $= "|item=" $ Esc(CleanItemName(ItemTemplate.GetItemFriendlyName(Item.ObjectID)));
		S $= "|item_t=" $ ItemTemplate.DataName;
		S $= GetUpgradeFields(XComHQ, Item, Item.InventorySlot == eInvSlot_PrimaryWeapon);
		Emit(S);
	}
}

//---------------------------------------------------------------------------------------
// Engineers and scientists: the crew who are not soldiers.
// Each one gets the status that the staff-slot drop-down shows.
// That status comes from X2StrategyGameRulesetDataStructures.GetStafferStatus, which is read-only.
//---------------------------------------------------------------------------------------
function ExportStaff(XComGameState_HeadquartersXCom XComHQ)
{
	local XComGameStateHistory History;
	local StateObjectReference Ref;
	local XComGameState_Unit Unit;
	local XComGameState_StaffSlot Slot;
	local array<XComGameState_Unit> Staff;
	local StaffUnitInfo Info;
	local EStaffStatus StaffStatus;
	local string S;

	History = `XCOMHISTORY;
	foreach XComHQ.Crew(Ref)
	{
		Unit = XComGameState_Unit(History.GetGameStateForObjectID(Ref.ObjectID));
		if (Unit != none && (Unit.IsEngineer() || Unit.IsScientist()))
			Staff.AddItem(Unit);
	}

	Emit("SECTION|name=staff|count=" $ Staff.Length);

	foreach Staff(Unit)
	{
		Info.UnitRef = Unit.GetReference();
		StaffStatus = class'X2StrategyGameRulesetDataStructures'.static.GetStafferStatus(Info);
		Slot = Unit.GetStaffSlot();

		S = "STAFF|id=" $ Unit.ObjectID;
		S $= "|name=" $ Esc(Unit.GetFullName());
		S $= "|type=" $ (Unit.IsEngineer() ? "engineer" : "scientist");
		S $= "|char_t=" $ Unit.GetMyTemplateName();
		S $= "|skill=" $ Unit.GetSkillLevel();
		S $= "|status=" $ (StaffStatus == eStaffStatus_Busy ? "busy" : "available");
		S $= "|status_text=" $ Esc(class'UIUtilities_Strategy'.default.m_strStaffStatus[StaffStatus]);
		// CanBeStaffed: alive, not injured, and the character template allows staffing.
		// Shen and Tygan have bStaffingAllowed=false.
		S $= "|assignable=" $ (Unit.CanBeStaffed() ? "1" : "0");
		// The current slot can refuse to let its staffer go, for example when taking the
		// engineer out of a power relay would leave too little power. The checks only read state.
		if (Slot != none && !Slot.CanStaffBeMoved())
			S $= "|movable=0";
		if (Slot != none)
		{
			S $= "|location=" $ Esc(Unit.GetLocation());
			S $= "|slot_t=" $ Slot.GetMyTemplateName();
			if (Slot.Room.ObjectID != 0)
				S $= "|room_id=" $ Slot.Room.ObjectID;
			else if (Slot.GetFacility() != none)
				S $= "|room_id=" $ Slot.GetFacility().Room.ObjectID;
		}
		if (Unit.ObjectID == XComHQ.GetShenReference().ObjectID || Unit.ObjectID == XComHQ.GetTyganReference().ObjectID)
			S $= "|head=1";
		if (Unit.IsInjured())
			S $= "|injured=1";
		Emit(S);
	}
}

// Returns the ladder (1 or 2) whose bronze medal the armory requires before this Tactical Legacy
// item can be equipped, or 0. Same check as UIArmory_Loadout.GetDisabledReason: weapons made by
// X2Item_TLE_Weapons need ladder 1, armor made by X2Item_TLE_Armor needs ladder 2. The high score
// comes from the player profile, not the save. Both calls only read.
static function int GetTLELadderLock(X2ItemTemplate ItemTemplate)
{
	local XComOnlineProfileSettings Profile;
	local int Ladder;

	if (ItemTemplate == none || ItemTemplate.ClassThatCreatedUs == none)
		return 0;
	if (X2WeaponTemplate(ItemTemplate) != none && ItemTemplate.ClassThatCreatedUs.Name == 'X2Item_TLE_Weapons')
		Ladder = 1;
	else if (X2ArmorTemplate(ItemTemplate) != none && ItemTemplate.ClassThatCreatedUs.Name == 'X2Item_TLE_Armor')
		Ladder = 2;
	else
		return 0;

	Profile = `XPROFILESETTINGS;
	if (Profile == none || Profile.Data == none)
		return 0;
	if (class'XComGameState_LadderProgress'.static.GetLadderMedalThreshold(Ladder, 0) > Profile.Data.GetLadderHighScore(Ladder))
		return Ladder;
	return 0;
}

// Returns "|upg_slots=..|upg_used=.." for a weapon that can take attachments and counts as a
// primary weapon (bPrimary), then "|upgrades=..|upgrades_t=.." if it has any. Returns "" for other
// items. Only the primary weapon can be upgraded: UIArmory_WeaponUpgrade opens the unit's
// eInvSlot_PrimaryWeapon, and GetWeaponUpgradeAvailability looks only at GetPrimaryWeapon.
// Pistols, swords and gremlins have NumUpgradeSlots too, but the game never offers them.
static function string GetUpgradeFields(XComGameState_HeadquartersXCom XComHQ, XComGameState_Item Item, bool bPrimary)
{
	local array<name> UpgradeNames;
	local name UpgradeName;
	local X2ItemTemplateManager ItemMgr;
	local X2WeaponTemplate WeaponTemplate;
	local X2WeaponUpgradeTemplate Upgrade;
	local string S, UpNames, UpTemplates;
	local int Slots;

	// Not GetMyWeaponUpgradeTemplates: it caches the templates on the item state.
	UpgradeNames = Item.GetMyWeaponUpgradeTemplateNames();

	// Same slot count as UIArmory_WeaponUpgrade.UpdateSlots.
	// The two bonus slots only count for a weapon with base slots.
	// See UIUtilities_Strategy.GetWeaponUpgradeAvailability.
	WeaponTemplate = X2WeaponTemplate(Item.GetMyTemplate());
	if (bPrimary && WeaponTemplate != none && WeaponTemplate.NumUpgradeSlots > 0)
	{
		Slots = WeaponTemplate.NumUpgradeSlots;
		if (XComHQ.bExtraWeaponUpgrade)
			Slots++;
		if (XComHQ.ExtraUpgradeWeaponCats.Find(WeaponTemplate.WeaponCat) != INDEX_NONE)
			Slots++;
		S = "|upg_slots=" $ Slots $ "|upg_used=" $ UpgradeNames.Length;
	}

	if (UpgradeNames.Length == 0)
		return S;

	ItemMgr = class'X2ItemTemplateManager'.static.GetItemTemplateManager();
	foreach UpgradeNames(UpgradeName)
	{
		Upgrade = X2WeaponUpgradeTemplate(ItemMgr.FindItemTemplate(UpgradeName));
		if (Upgrade == none)
			continue;
		UpNames $= (UpNames == "" ? "" : ",") $ Esc(Upgrade.GetItemFriendlyName());
		UpTemplates $= (UpTemplates == "" ? "" : ",") $ Upgrade.DataName;
	}
	return S $ "|upgrades=" $ UpNames $ "|upgrades_t=" $ UpTemplates;
}

// Cosmetic off-hand items, such as WristBladeLeft_MG, have no localized name.
static function string CleanItemName(string ItemName)
{
	if (InStr(ItemName, "has no FriendlyName") != -1)
		return "";
	return ItemName;
}

//---------------------------------------------------------------------------------------
// Missions: only the ones visible on the geoscape. Visible means Available == true.
//---------------------------------------------------------------------------------------
function ExportMissions(XComGameState_HeadquartersXCom XComHQ)
{
	local XComGameState_MissionSite Mission;
	local array<XComGameState_MissionSite> Visible;

	foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_MissionSite', Mission)
	{
		if (Mission.Available)
			Visible.AddItem(Mission);
	}

	Emit("SECTION|name=missions|count=" $ Visible.Length);

	foreach Visible(Mission)
	{
		ExportMission(XComHQ, Mission);
	}
}

function ExportMission(XComGameState_HeadquartersXCom XComHQ, XComGameState_MissionSite Mission)
{
	local X2MissionSourceTemplate Source;
	local XComGameState_WorldRegion Region;
	local string S, FailReason;
	local int MinRank, MaxRank;
	local bool bLocked, bCanLaunch;

	Source = Mission.GetMissionSource();
	Region = Mission.GetWorldRegion();

	S = "MISSION|id=" $ Mission.ObjectID;
	S $= "|source=" $ Esc(Source != none ? Source.MissionPinLabel : "");
	S $= "|source_t=" $ Mission.Source;
	S $= "|mission=" $ Esc(Mission.GetMissionObjectiveText());
	S $= "|mission_t=" $ Mission.GeneratedMission.Mission.MissionName;
	S $= "|op=" $ Esc(Mission.GeneratedMission.BattleOpName);
	S $= "|region=" $ Esc(Region != none ? Region.GetMyTemplate().DisplayName : "");
	S $= "|region_t=" $ (Region != none ? Region.GetMyTemplateName() : '');
	S $= "|difficulty=" $ Esc(Mission.GetMissionDifficultyLabel(true));
	S $= "|reward=" $ Esc(Mission.GetRewardAmountString());
	if (Mission.Expiring)
		S $= "|expires_h=" $ Mission.GetHoursRemaining();
	// Same as the map pin's "about to expire" marker. See UIStrategyMapItem.UpdateExpiration.
	if (Mission.AboutToExpire())
		S $= "|expiring=1";
	bLocked = IsMissionLocked(Mission, Source, Region);
	bCanLaunch = Mission.CanLaunchMission(FailReason) && !bLocked;
	S $= "|can_launch=" $ (bCanLaunch ? "1" : "0");
	if (bLocked)
		S $= "|locked=1";
	if (FailReason != "")
		S $= "|launch_block=" $ Esc(FailReason);
	if (Mission.HasRankLimits(MinRank, MaxRank))
		S $= "|rank_limit=" $ MinRank $ "-" $ MaxRank;
	if (Mission.GeneratedMission.Mission.MaxSoldiers > 0)
		S $= "|max_soldiers=" $ Mission.GeneratedMission.Mission.MaxSoldiers;
	// The squad size that UISquadSelect uses.
	// The call is read-only. It reads HQ fields and the mission's sitreps.
	S $= "|squad_max=" $ class'X2StrategyGameRulesetDataStructures'.static.GetMaxSoldiersAllowedOnMission(Mission);
	Emit(S);

	ExportMissionRewards(Mission);
	ExportMissionSitreps(Mission, Source);
	ExportMissionDarkEvent(Mission);
	ExportMissionChosen(Mission, Region);
	ExportMissionEnemies(XComHQ, Mission);
}

// True when the mission screen shows "Mission locked".
// CanLaunchMission does not cover this, for two reasons. Each UIMission subclass has its own
// CanTakeMission. And XComHQPresentationLayer.OnMissionSelected picks the screen by mission source.
// Only fields are read here.
static function bool IsMissionLocked(XComGameState_MissionSite Mission, X2MissionSourceTemplate Source, XComGameState_WorldRegion Region)
{
	if (!Mission.bNotAtThreshold)
		return false;

	// UIMission_AlienFacility: unlocked once its region is contacted
	if (Mission.Source == 'MissionSource_AlienNetwork')
		return Region == none || !Region.HaveMadeContact();

	// UIMission_GPIntelOptions (Broadcast), UIMission_GoldenPath, UIMission_ChosenStronghold
	if (Mission.Source == 'MissionSource_Broadcast' || Mission.Source == 'MissionSource_ChosenStronghold'
		|| (Source != none && Source.bGoldenPath))
		return true;

	// Every other mission screen always lets the player take the mission
	return false;
}

function ExportMissionRewards(XComGameState_MissionSite Mission)
{
	local StateObjectReference RewardRef;
	local XComGameState_Reward Reward;
	local XComGameState_Unit Unit;
	local X2SoldierClassTemplate ClassTemplate;
	local string S;

	foreach Mission.Rewards(RewardRef)
	{
		Reward = XComGameState_Reward(`XCOMHISTORY.GetGameStateForObjectID(RewardRef.ObjectID));
		if (Reward == none)
			continue;
		S = "M_REWARD|id=" $ Mission.ObjectID
			$ "|reward=" $ Esc(Reward.GetRewardString())
			$ "|reward_t=" $ Reward.GetMyTemplateName();
		// Unit rewards (soldier, rookie, captured soldier, scientist, engineer): the unit the reward
		// already holds. Soldiers also get rank and class. Stats are never written: they were rolled.
		Unit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Reward.RewardObjectReference.ObjectID));
		if (Unit != none)
		{
			S $= "|unit_id=" $ Unit.ObjectID;
			if (Unit.IsSoldier())
			{
				ClassTemplate = Unit.GetSoldierClassTemplate();
				S $= "|rank=" $ Esc(class'X2ExperienceConfig'.static.GetRankName(Unit.GetRank(), Unit.GetSoldierClassTemplateName()));
				S $= "|class=" $ Esc(ClassTemplate != none ? ClassTemplate.DisplayName : "");
				S $= "|class_t=" $ Unit.GetSoldierClassTemplateName();
			}
		}
		Emit(S);
	}
}

function ExportMissionSitreps(XComGameState_MissionSite Mission, X2MissionSourceTemplate Source)
{
	local X2SitRepTemplateManager SitRepMgr;
	local X2SitRepTemplate SitRep;
	local name SitRepName;

	// Mirror UIMission.UpdateSitreps: some mission sources hide sitreps from the player.
	if (Source != none && Source.bBlockSitrepDisplay)
	{
		if (Mission.GeneratedMission.SitReps.Length > 0)
			Emit("M_SITREP|id=" $ Mission.ObjectID $ "|hidden=1");
		return;
	}

	SitRepMgr = class'X2SitRepTemplateManager'.static.GetSitRepTemplateManager();
	foreach Mission.GeneratedMission.SitReps(SitRepName)
	{
		SitRep = SitRepMgr.FindSitRepTemplate(SitRepName);
		if (SitRep == none)
			continue;
		Emit("M_SITREP|id=" $ Mission.ObjectID
			$ "|sitrep=" $ Esc(SitRep.GetFriendlyName())
			$ "|sitrep_t=" $ SitRepName
			$ "|negative=" $ (SitRep.bNegativeEffect ? "1" : "0")
			$ "|desc=" $ Esc(SitRep.Description));
	}
}

function ExportMissionDarkEvent(XComGameState_MissionSite Mission)
{
	local XComGameState_DarkEvent DarkEvent;

	if (!Mission.HasDarkEvent())
		return;

	DarkEvent = Mission.GetDarkEvent();
	if (DarkEvent == none)
		return;

	if (DarkEvent.bSecretEvent)
	{
		// Hidden dark event: only what the UI shows, never the template.
		// What the UI shows is the secret title.
		Emit("M_DARKEVENT|id=" $ Mission.ObjectID $ "|hidden=1"
			$ "|de_id=" $ DarkEvent.ObjectID
			$ "|de=" $ Esc(DarkEvent.GetDisplayName())
			$ "|de_t=HIDDEN"
			$ "|pre=" $ Esc(DarkEvent.GetPreMissionText()));
	}
	else
	{
		Emit("M_DARKEVENT|id=" $ Mission.ObjectID $ "|hidden=0"
			$ "|de_id=" $ DarkEvent.ObjectID
			$ "|de=" $ Esc(DarkEvent.GetDisplayName())
			$ "|de_t=" $ DarkEvent.GetMyTemplateName()
			$ "|summary=" $ Esc(DarkEvent.GetSummary())
			$ "|pre=" $ Esc(DarkEvent.GetPreMissionText()));
	}
}

function ExportMissionChosen(XComGameState_MissionSite Mission, XComGameState_WorldRegion Region)
{
	local XComGameState_HeadquartersAlien AlienHQ;
	local XComGameState_AdventChosen Chosen;
	local XComGameState_ResistanceFaction Faction;
	local XComGameState_MissionSiteChosenAssault Assault;
	local X2MissionSourceTemplate Source;
	local array<name> Tags;
	local name Tag;
	local int AppearPct, Spawns;

	AlienHQ = XComGameState_HeadquartersAlien(`XCOMHISTORY.GetSingleGameStateObjectForClass(class'XComGameState_HeadquartersAlien', true));
	Assault = XComGameState_MissionSiteChosenAssault(Mission);
	if (Assault != none)
	{
		// The Chosen attacking the Avenger. AddChosenTacticalTagsToMission only puts the attacker
		// on this mission, whoever controls the region.
		Chosen = XComGameState_AdventChosen(`XCOMHISTORY.GetGameStateForObjectID(Assault.AttackingChosen.ObjectID));
		if (Chosen != none && Chosen.bDefeated)
			Chosen = none;
	}
	else if (Mission.Source == 'MissionSource_ChosenStronghold')
	{
		// A stronghold has no region. Its owner is the rival of the mission's faction,
		// as in UIMission_ChosenStronghold.GetChosen, which has no other check. The mission
		// only exists after the Chosen has met XCOM and goes away when the Chosen is defeated.
		Faction = Mission.GetResistanceFaction();
		if (Faction != none)
			Chosen = Faction.GetRivalChosen();
	}
	else
	{
		if (Region == none)
			return;

		Chosen = Region.GetControllingChosen();

		// Same visibility rule as UIMission.UpdateChosen
		if (AlienHQ == none || !AlienHQ.bChosenActive || Chosen == none || !Chosen.bMetXCom || Chosen.bDefeated)
			Chosen = none;
	}

	if (Chosen == none)
		return;

	// appear_pct follows AddChosenTacticalTagsToMission in its order. The game decides when the
	// mission is created; this is the rule with today's counters.
	Source = Mission.GetMissionSource();
	if (Assault != none || Mission.Source == 'MissionSource_Final' || Chosen.StrongholdMission.ObjectID == Mission.ObjectID)
		AppearPct = 100;
	else if (class'XComGameState_HeadquartersAlien'.default.ExcludeChosenMissionSources.Find(Mission.Source) != INDEX_NONE)
		AppearPct = 0;
	else if (Chosen.NumEncounters == 0 || (Source != none && Source.bGoldenPath))
		AppearPct = 100;
	else
		AppearPct = ChosenAppearPct(AlienHQ, Chosen);

	// Spoiler: whether the game already put this Chosen's spawning tag on the mission. Any level's
	// tag counts. GetSpawningTag only reads the template's progression data.
	Tags = Chosen.GetMyTemplate().ChosenProgressionData.SpawningTags;
	foreach Tags(Tag)
	{
		if (Tag != '' && Mission.TacticalGameplayTags.Find(Tag) != INDEX_NONE)
			Spawns = 1;
	}

	Emit("M_CHOSEN|id=" $ Mission.ObjectID
		$ "|chosen=" $ Esc(Chosen.GetChosenName())
		$ "|class=" $ Esc(Chosen.GetChosenClassName())
		$ "|chosen_t=" $ Chosen.GetMyTemplateName()
		$ "|appear_pct=" $ AppearPct
		$ "|spawns=" $ Spawns);
}

function ExportMissionEnemies(XComGameState_HeadquartersXCom XComHQ, XComGameState_MissionSite Mission)
{
	local int NumUnits;
	local array<X2CharacterTemplate> Templates;
	local X2CharacterTemplate CharTemplate;
	local array<X2CharacterTemplate> Shown;
	local array<string> Crew;
	local string Names, TemplateNames, CrewNames, CrewField;
	local int Unknown, i;

	// Enemy info is only shown when the Shadow Chamber is built.
	// See UIMission.IsShadowChamberConstructed.
	if (XComHQ.GetFacilityByName('ShadowChamber') == none)
	{
		Emit("M_ENEMIES|id=" $ Mission.ObjectID $ "|status=no_shadow_chamber");
		return;
	}

	// We never generate the encounter data ourselves.
	// Generating it would roll the random number generator (RNG) and write state.
	// The encounter data is filled in when the player opens this mission's screen.
	if (Mission.SelectedMissionData.SelectedMissionScheduleName == '')
	{
		Emit("M_ENEMIES|id=" $ Mission.ObjectID $ "|status=not_cached");
		return;
	}

	Mission.GetShadowChamberMissionInfo(NumUnits, Templates);

	foreach Templates(CharTemplate)
	{
		if (CharTemplate == none || CharTemplate.bIsCivilian || CharTemplate.bHideInShadowChamber)
			continue;

		Shown.AddItem(CharTemplate);
		if (XComHQ.HasSeenCharacterTemplate(CharTemplate))
		{
			Names $= (Names == "" ? "" : ",") $ Esc(CharTemplate.strCharacterName);
			TemplateNames $= (TemplateNames == "" ? "" : ",") $ CharTemplate.DataName;
		}
		else
		{
			Unknown++;
		}
	}

	// crew_t names the template behind each entry of shadow_crew, in the panel's order, and
	// "Unknown" where the panel shows unknown. The game wrote shadow_crew from the same cached
	// list (UpdateShadowChamberStrings), so entries match by position and name. Left out when
	// the two lists differ in length.
	if (Mission.m_strShadowCrew != "")
	{
		ParseStringIntoArray(Mission.m_strShadowCrew, Crew, ", ", false);
		if (Crew.Length == Shown.Length)
		{
			for (i = 0; i < Shown.Length; i++)
				CrewNames $= (i == 0 ? "" : ",") $ (Crew[i] == Shown[i].strCharacterName ? string(Shown[i].DataName) : "Unknown");
			CrewField = "|crew_t=" $ CrewNames;
		}
	}

	// shadow_count and shadow_crew are the two texts the Shadow Chamber panel shows.
	// See UIMission.UpdateShadowChamber. Both texts were fixed when the game wrote its cache.
	// types is judged now, so it may name types that the panel shows as unknown.
	Emit("M_ENEMIES|id=" $ Mission.ObjectID $ "|status=ok"
		$ "|count=" $ NumUnits
		$ "|shadow_count=" $ Esc(Mission.m_strShadowCount)
		$ "|shadow_crew=" $ Esc(Mission.m_strShadowCrew)
		$ CrewField
		$ "|types=" $ Names
		$ "|types_t=" $ TemplateNames
		$ "|unknown_types=" $ Unknown
		$ "|cached_fl=" $ Mission.SelectedMissionData.ForceLevel
		$ "|cached_al=" $ Mission.SelectedMissionData.AlertLevel);
}

//---------------------------------------------------------------------------------------
// Helpers
//---------------------------------------------------------------------------------------
function Emit(string Body)
{
	LineCount++;
	`log("XSE|" $ Body,, 'XSE');
}

function EmitEncodingTest()
{
	local XComGameState_Unit Unit;
	local array<XComGameState_Unit> Soldiers;
	local string Sample;

	Soldiers = class'UIUtilities_Strategy'.static.GetXComHQ().GetSoldiers();
	if (Soldiers.Length > 0)
	{
		Unit = Soldiers[0];
		Sample = Unit.GetSoldierClassTemplate() != none ? Unit.GetSoldierClassTemplate().DisplayName : "";
	}
	Emit("ENCTEST|raw=" $ Sample $ "|esc=" $ Esc(Sample));
}

// Gets the strategy ruleset's clock when there is one, else the GameTime state in the history.
static function bool GetGameTime(out TDateTime T)
{
	local X2StrategyGameRuleset Rules;
	local XComGameState_GameTime TimeState;

	Rules = `STRATEGYRULES;
	if (Rules != none)
	{
		T = Rules.GameTime;
		return true;
	}

	TimeState = XComGameState_GameTime(`XCOMHISTORY.GetSingleGameStateObjectForClass(class'XComGameState_GameTime', true));
	if (TimeState == none)
		return false;
	T = TimeState.CurrentTime;
	return true;
}

static function string GetGameDateString()
{
	local TDateTime T;

	if (!GetGameTime(T))
		return "unknown";

	return T.m_iYear $ "-" $ Pad2(T.m_iMonth) $ "-" $ Pad2(T.m_iDay)
		$ "T" $ Pad2(class'X2StrategyGameRulesetDataStructures'.static.GetHour(T)) $ ":"
		$ Pad2(class'X2StrategyGameRulesetDataStructures'.static.GetMinute(T));
}

static function string Pad2(int N)
{
	return (N < 10 ? "0" : "") $ N;
}

// Removes the <...> markup that the UI wraps around strings. The markup is font and color tags.
static function string StripTags(string In)
{
	local int Open, Close;
	local string Out;

	Out = In;
	Open = InStr(Out, "<");
	while (Open != -1)
	{
		Close = InStr(Mid(Out, Open), ">");
		if (Close == -1)
			break;
		Out = Left(Out, Open) $ Mid(Out, Open + Close + 1);
		Open = InStr(Out, "<");
	}
	return Out;
}

// Escapes a string to ASCII-safe text, so the log survives whatever encoding Launch.log uses.
static function string Esc(string In)
{
	local int i, Code;
	local string C, Out;

	In = StripTags(In);
	for (i = 0; i < Len(In); i++)
	{
		C = Mid(In, i, 1);
		Code = Asc(C);
		if (Code == 92)                 // backslash
			Out $= "\\\\";
		else if (Code == 10)
			Out $= "\\n";
		else if (Code == 13)
			continue;
		else if (Code == 124 || Code == 61 || Code < 32 || Code > 126)   // '|', '=', control, non-ASCII
			Out $= "\\u" $ Hex4(Code);
		else
			Out $= C;
	}
	return Out;
}

static function string Hex4(int Code)
{
	local string Digits, Out;
	local int i;

	Digits = "0123456789ABCDEF";
	for (i = 0; i < 4; i++)
	{
		Out = Mid(Digits, Code & 15, 1) $ Out;
		Code = Code >> 4;
	}
	return Out;
}
