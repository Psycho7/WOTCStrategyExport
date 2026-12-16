//---------------------------------------------------------------------------------------
//  WOTC Strategy Export - read-only strategy info exporter.
//---------------------------------------------------------------------------------------
class X2DownloadableContentInfo_WOTCStrategyExport extends X2DownloadableContentInfo;

static event OnLoadedSavedGame()
{}

static event InstallNewCampaign(XComGameState StartState)
{}

// Console command (needs the game started with -allowconsole): XSEExport
exec function XSEExport()
{
	class'XSE_Exporter'.static.Run("console");
}
