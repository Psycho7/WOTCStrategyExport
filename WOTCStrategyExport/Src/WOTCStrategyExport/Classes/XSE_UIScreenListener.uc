//---------------------------------------------------------------------------------------
//  XSE_UIScreenListener
//  Triggers an export when the player is on the Avenger, the geoscape, a mission
//  screen, squad select or one of the strategy decision screens, and writes one PHASE
//  line when a tactical map starts.
//  No class overrides; listens only.
//  Never keeps a reference to a screen, HQPRES or any other actor: state that must outlive
//  a map lives on the DLCInfo class defaults.
//---------------------------------------------------------------------------------------
class XSE_UIScreenListener extends UIScreenListener;

var string PendingTrigger;      // trigger of the event that last scheduled the timer
var string PendingHow;          // "open" or "focus"
var bool bLastFireOffScreen;    // the last timer fire ended in SKIP reason=not_on_trigger_screen

event OnInit(UIScreen Screen)
{
	if (UITacticalHUD(Screen) != none)
	{
		class'XSE_Exporter'.static.RunPhase("tactical");
		return;
	}

	Consider(Screen, "open");
}

event OnReceiveFocus(UIScreen Screen)
{
	Consider(Screen, "focus");
}

function Consider(UIScreen Screen, string How)
{
	local string Where;
	local Actor TimerHost;

	Where = GetTriggerScreenName(Screen);
	if (Where == "")
		return;

	// Decision screens trigger on open only. But they often open under their own popups
	// (research report, unlock alerts, new order cards, promotion popups), so the open
	// fire lands on the popup and is skipped; the focus they get once it closes is then
	// the only chance to export.
	if (How == "focus" && !IsFocusTriggerScreen(Where) && !bLastFireOffScreen)
		return;

	PendingTrigger = Where $ "_" $ How;
	PendingHow = How;

	// Debounce: screens often fire several events in a row; export once, shortly after
	// they settle (UIMission caches its Shadow Chamber data during setup).
	// The timer must live on a non-static actor (WorldInfo is bStatic and refuses timers).
	// HQPRES is a new object after every map change (load, tactical <-> strategy); what
	// happens to a timer still pending on the old one is unverified.
	TimerHost = `HQPRES;
	if (TimerHost == none)
		TimerHost = Screen;
	if (TimerHost == none)
	{
		DelayedExport();
		return;
	}
	TimerHost.ClearTimer('DelayedExport', self);
	TimerHost.SetTimer(0.75, false, 'DelayedExport', self);
}

// Short name used in trigger=, or "" when the screen does not trigger exports.
// Subclasses are tested before their parents.
static function string GetTriggerScreenName(UIScreen Screen)
{
	if (UIFacilityGrid(Screen) != none)
		return "avenger";
	if (UIStrategyMap(Screen) != none)
		return "geoscape";
	if (UIMission(Screen) != none)
		return "mission_screen";
	if (UISquadSelect(Screen) != none)
		return "squad_select";

	// The research, Shadow Chamber and schematic archives subclass UIChooseResearch but
	// only list finished projects.
	if (UIResearchArchives(Screen) != none || UIShadowChamberArchives(Screen) != none || UISchematicArchives(Screen) != none)
		return "";
	if (UIChooseResearch(Screen) != none)
		return "choose_research";
	if (UIChooseProject(Screen) != none)
		return "choose_project";
	if (UIResistanceReport(Screen) != none)
		return "resistance_report";
	if (UIStrategyPolicy(Screen) != none)
		return "resistance_orders";
	if (UICovertActions(Screen) != none)
		return "covert_actions";
	if (UIArmory_PromotionHero(Screen) != none)
		return "promotion_hero";
	if (UIArmory_PromotionPsiOp(Screen) != none)
		return "promotion_psi";
	if (UIArmory_Promotion(Screen) != none)
		return "promotion";
	if (UIBlackMarket_Buy(Screen) != none)
		return "black_market_buy";
	if (UIBlackMarket_Sell(Screen) != none)
		return "black_market_sell";
	if (UIOfficerTrainingSchool(Screen) != none)
		return "gts";
	return "";
}

// The four original screens trigger on focus too; the decision screens only on open.
static function bool IsFocusTriggerScreen(string Where)
{
	return Where == "avenger" || Where == "geoscape" || Where == "mission_screen" || Where == "squad_select";
}

function DelayedExport()
{
	local UIScreen Top;
	local string Trigger, Line;
	local int HistoryIndex;

	bLastFireOffScreen = false;

	// Outside strategy the exporter writes SKIP reason=not_in_strategy.
	if (`HQPRES == none)
	{
		class'XSE_Exporter'.static.Run(PendingTrigger);
		return;
	}

	// Name the screen on top now, not the one that raised the event: closing a chain of
	// screens (ClearUIToHUD, the end-of-month report) refocuses the Avenger or the
	// geoscape on the way, while the screen left on top is another one or a popup.
	// The screen is only held in a local; no function on it is called.
	Top = `HQPRES.ScreenStack.GetCurrentScreen();
	Trigger = GetTriggerScreenName(Top);
	if (Trigger == "")
	{
		bLastFireOffScreen = true;
		Line = "XSE|SKIP|trigger=" $ PendingTrigger $ "|reason=not_on_trigger_screen|screen="
			$ class'XSE_Exporter'.static.ScreenClassName(Top);
		`log(Line,, 'XSE');
		return;
	}
	Trigger $= "_" $ PendingHow;

	// Skip if neither the load nor the game state changed since the last automatic export.
	HistoryIndex = `XCOMHISTORY.GetCurrentHistoryIndex();
	if (class'X2DownloadableContentInfo_WOTCStrategyExport'.static.IsUnchangedSinceAutoExport(HistoryIndex))
	{
		Line = "XSE|SKIP|trigger=" $ Trigger $ "|reason=unchanged|load="
			$ class'X2DownloadableContentInfo_WOTCStrategyExport'.static.GetLoadNum() $ "|history=" $ HistoryIndex;
		`log(Line,, 'XSE');
		return;
	}

	// Only a written block counts: SKIP reason=not_in_strategy leaves the dedup state alone.
	if (class'XSE_Exporter'.static.Run(Trigger))
		class'X2DownloadableContentInfo_WOTCStrategyExport'.static.RecordAutoExport(HistoryIndex);
}

defaultproperties
{
	ScreenClass = none
}
