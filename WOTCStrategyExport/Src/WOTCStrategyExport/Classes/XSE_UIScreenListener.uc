//---------------------------------------------------------------------------------------
//  XSE_UIScreenListener
//  Triggers an export when the player is on the Avenger, the geoscape, a mission
//  screen or squad select. No class overrides; listens only.
//---------------------------------------------------------------------------------------
class XSE_UIScreenListener extends UIScreenListener;

var string PendingTrigger;
var int LastExportedHistoryIndex;

event OnInit(UIScreen Screen)
{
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
	// The timer must live on a non-static actor (WorldInfo is bStatic and refuses timers):
	// the HQ presentation layer persists for the whole strategy session.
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

	// Skip if nothing in the game state changed since the last automatic export.
	HistoryIndex = `XCOMHISTORY.GetCurrentHistoryIndex();
	if (HistoryIndex == LastExportedHistoryIndex)
	{
		`log("XSE|SKIP|trigger=" $ PendingTrigger $ "|reason=unchanged|history=" $ HistoryIndex,, 'XSE');
		return;
	}
	LastExportedHistoryIndex = HistoryIndex;

	class'XSE_Exporter'.static.Run(PendingTrigger);
}

defaultproperties
{
	ScreenClass = none
	LastExportedHistoryIndex = -1
}
