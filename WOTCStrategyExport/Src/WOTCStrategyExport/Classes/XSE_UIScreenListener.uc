//---------------------------------------------------------------------------------------
//  XSE_UIScreenListener
//  Triggers an export when the player is on the Avenger, the geoscape, a mission screen
//  or squad select. The strategy decision screens trigger an export too.
//  Leaving an armory screen triggers an export wherever the player lands.
//  Writes one PHASE line when a tactical map starts.
//  No class overrides; listens only.
//  Never keeps a reference to a screen, HQPRES or any other actor.
//  State that must outlive a map lives on the DLCInfo class defaults.
//---------------------------------------------------------------------------------------
class XSE_UIScreenListener extends UIScreenListener;

var string PendingTrigger;      // trigger of the event that last scheduled the timer
var string PendingHow;          // "open", "focus" or "leave"
var bool bLastFireOffScreen;    // the last timer fire ended in SKIP reason=not_on_trigger_screen
var bool bWaitingForLanding;    // SKIP reason=in_flight was written and the timer polls for the landing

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

// Perks bought in a promotion screen and gear changed in the armory are committed while
// the player is on a screen that does not trigger exports. Closing the armory screen can
// land on another such screen, for example the armory main menu or a facility.
// So removing these screens triggers an export that skips the top-screen check.
// The removed screen is only passed to GetLeaveScreenName. No function on it is called.
event OnRemoved(UIScreen Screen)
{
	local string Where;
	local Actor TimerHost;

	Where = GetLeaveScreenName(Screen);
	if (Where == "")
		return;

	// The removed screen cannot host the timer. Without HQPRES the game is not in strategy.
	TimerHost = `HQPRES;
	if (TimerHost == none)
		return;

	PendingTrigger = Where $ "_leave";
	PendingHow = "leave";
	TimerHost.ClearTimer('DelayedExport', self);
	TimerHost.SetTimer(0.75, false, 'DelayedExport', self);
}

function Consider(UIScreen Screen, string How)
{
	local string Where;
	local Actor TimerHost;

	Where = GetTriggerScreenName(Screen);
	if (Where == "")
		return;

	// Decision screens trigger on open only. But they often open under their own popups.
	// Examples are the research report, unlock alerts, new order cards and promotion popups.
	// So the open fire lands on the popup and is skipped. The focus the decision screen
	// gets once the popup closes is then the only chance to export.
	if (How == "focus" && !IsFocusTriggerScreen(Where) && !bLastFireOffScreen)
		return;

	PendingTrigger = Where $ "_" $ How;
	PendingHow = How;

	// Debounce: screens often fire several events in a row. Export once, shortly after
	// they settle. UIMission caches its Shadow Chamber data during setup.
	// The timer must live on a non-static actor. WorldInfo is bStatic and refuses timers.
	// HQPRES is a new object after every map change: a load, or tactical <-> strategy.
	// What happens to a timer still pending on the old HQPRES is unverified.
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

// Returns the short name used in trigger=, or "" when the screen does not trigger exports.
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

// Returns the short name used in trigger=<name>_leave, or "" when removing the screen
// does not trigger an export. Subclasses are tested before their parents.
static function string GetLeaveScreenName(UIScreen Screen)
{
	if (UIArmory_PromotionHero(Screen) != none)
		return "promotion_hero";
	if (UIArmory_PromotionPsiOp(Screen) != none)
		return "promotion_psi";
	if (UIArmory_Promotion(Screen) != none)
		return "promotion";
	if (UIArmory_Loadout(Screen) != none)
		return "loadout";
	if (UIArmory_WeaponUpgrade(Screen) != none)
		return "weapon_upgrade";
	if (UIArmory_Implants(Screen) != none)
		return "implants";
	if (UIArmory_MainMenu(Screen) != none)
		return "armory";
	return "";
}

// Returns true for the four original screens, which trigger on focus too.
// The decision screens trigger only on open.
static function bool IsFocusTriggerScreen(string Where)
{
	return Where == "avenger" || Where == "geoscape" || Where == "mission_screen" || Where == "squad_select";
}

function DelayedExport()
{
	local UIScreen Top;
	local Actor TimerHost;
	local string Trigger, Line;
	local int HistoryIndex;

	bLastFireOffScreen = false;

	// Outside strategy the exporter writes SKIP reason=not_in_strategy.
	if (`HQPRES == none)
	{
		// The flight ended in a mission. A line here would follow PHASE and hide it.
		if (bWaitingForLanding)
		{
			bWaitingForLanding = false;
			return;
		}
		class'XSE_Exporter'.static.Run(PendingTrigger);
		return;
	}

	// Remaining times are wrong during a flight. Landing need not refocus the geoscape,
	// so poll until then. The exporter writes SKIP reason=in_flight, once per flight.
	if (class'XSE_Exporter'.static.IsPausedForFlight())
	{
		if (!bWaitingForLanding)
			class'XSE_Exporter'.static.Run(PendingTrigger);
		bWaitingForLanding = true;
		TimerHost = `HQPRES;
		TimerHost.ClearTimer('DelayedExport', self);
		TimerHost.SetTimer(0.5, false, 'DelayedExport', self);
		return;
	}
	bWaitingForLanding = false;

	// A leave trigger exports whatever screen is on top. Dedup still applies.
	if (PendingHow == "leave")
	{
		Trigger = PendingTrigger;
	}
	else
	{
		// Name the screen on top now, not the one that raised the event. Closing a chain of
		// screens refocuses the Avenger or the geoscape on the way. Examples of such a chain are
		// ClearUIToHUD and the end-of-month report. But the screen left on top is another one or a popup.
		// The screen is only held in a local. No function on it is called.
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
	}

	// Skip if neither the load nor the game state changed since the last automatic export.
	HistoryIndex = `XCOMHISTORY.GetCurrentHistoryIndex();
	if (class'X2DownloadableContentInfo_WOTCStrategyExport'.static.IsUnchangedSinceAutoExport(HistoryIndex))
	{
		Line = "XSE|SKIP|trigger=" $ Trigger $ "|reason=unchanged|load="
			$ class'X2DownloadableContentInfo_WOTCStrategyExport'.static.GetLoadNum() $ "|history=" $ HistoryIndex;
		`log(Line,, 'XSE');
		return;
	}

	// Only a written block counts: a SKIP leaves the dedup state alone.
	if (class'XSE_Exporter'.static.Run(Trigger))
		class'X2DownloadableContentInfo_WOTCStrategyExport'.static.RecordAutoExport(HistoryIndex);
}

defaultproperties
{
	ScreenClass = none
}
