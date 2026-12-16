//---------------------------------------------------------------------------------------
//  XSE_UIScreenListener
//  Triggers an export when the player is on the Avenger, the geoscape, a mission
//  screen or squad select, and writes one PHASE line when a tactical map starts.
//  No class overrides; listens only.
//  Never keeps a reference to a screen, HQPRES or any other actor: state that must outlive
//  a map lives on the DLCInfo class defaults.
//---------------------------------------------------------------------------------------
class XSE_UIScreenListener extends UIScreenListener;

var string PendingTrigger;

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

	if (UIFacilityGrid(Screen) != none)
		Where = "avenger";
	else if (UIStrategyMap(Screen) != none)
		Where = "geoscape";
	else if (UIMission(Screen) != none)
		Where = "mission_screen";
	else if (UISquadSelect(Screen) != none)
		Where = "squad_select";
	else
		return;

	PendingTrigger = Where $ "_" $ How;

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

function DelayedExport()
{
	local int HistoryIndex;
	local string Line;

	// Skip if neither the load nor the game state changed since the last automatic export.
	HistoryIndex = `XCOMHISTORY.GetCurrentHistoryIndex();
	if (class'X2DownloadableContentInfo_WOTCStrategyExport'.static.IsUnchangedSinceAutoExport(HistoryIndex))
	{
		Line = "XSE|SKIP|trigger=" $ PendingTrigger $ "|reason=unchanged|load="
			$ class'X2DownloadableContentInfo_WOTCStrategyExport'.static.GetLoadNum() $ "|history=" $ HistoryIndex;
		`log(Line,, 'XSE');
		return;
	}

	// Only a written block counts: SKIP reason=not_in_strategy leaves the dedup state alone.
	if (class'XSE_Exporter'.static.Run(PendingTrigger))
		class'X2DownloadableContentInfo_WOTCStrategyExport'.static.RecordAutoExport(HistoryIndex);
}

defaultproperties
{
	ScreenClass = none
}
