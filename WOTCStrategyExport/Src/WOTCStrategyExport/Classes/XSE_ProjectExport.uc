//---------------------------------------------------------------------------------------
//  XSE_ProjectExport
//  The "projects" section: what can still be researched, built or bought, for planning.
//
//  PJ: one-time projects not done, not in progress, paused, queued or being built, not
//      breakthroughs, not blocked, hidden or obsolete. Lab and Shadow Chamber research, Proving
//      Ground projects, one-time items (schematics), unique facilities and their upgrades.
//  PJ_ALT: one line per alternative requirement set of a PJ (DLC techs have them).
//  PJ_REPEAT: repeatable or per-unit things at their unit price: repeatable techs, items that can
//      be built again and again, non-unique facilities and their upgrades.
//
//  Read-only like XSE_Exporter. Never calls XComHQ.GetAvailableTechsForResearch(), which may roll a
//  breakthrough and submit a game state; the filters of the game's lists are repeated instead.
//  All checks used here only read: IsTechAvailableForResearch's parts (bBlocked,
//  ShouldTechBeHidden, TechIsResearched, IsTechCurrentlyBeingResearched), the Meets* family of
//  XComGameState_HeadquartersXCom, HasItem, GetNumItemBeingBuilt, HasFacility, IsBuildingFacility,
//  GetPendingFacilityDiscountPercent, GetScaledStrategyCost. The Meets* checks run a requirement's
//  SpecialRequirementsFn like MeetsAllStrategyRequirements already does elsewhere in the export.
//  Costs are priced like the screens price them now, with the same scalars and discounts as the
//  matching XSE_Exporter records.
//  Every template list has a display-name list next to it, named the way the game's own
//  requirement and cost texts name them (UIUtilities_Strategy.GetTechReqString, GetReqString,
//  GetStrategyReqString, GetStrategyCostString): template DisplayName fields, the item's
//  GetItemFriendlyName() without an item state, the objective's Title. These only read localized
//  template fields; the templates are looked up with the managers' Find* functions.
//---------------------------------------------------------------------------------------
class XSE_ProjectExport extends Object;

static function Export(XSE_Exporter Exporter, XComGameState_HeadquartersXCom XComHQ)
{
	local array<string> Lines;
	local string S;
	local int Count;

	Lines.Length = 0;
	AddTechs(XComHQ, Lines, Count);
	AddItems(XComHQ, Lines, Count);
	AddFacilities(XComHQ, Lines, Count);
	AddUpgrades(XComHQ, Lines, Count);

	Exporter.Emit("SECTION|name=projects|count=" $ Count);
	foreach Lines(S)
		Exporter.Emit(S);
}

//---------------------------------------------------------------------------------------
// Techs: every XComGameState_Tech. A tech template without a state cannot be researched in this
// campaign and is not listed.
// visible: the tech would be in UIChooseResearch (labs), the Shadow Chamber list or UIChooseProject
// now, which needs the Shadow Chamber or Proving Ground built for those two kinds, and
// MeetsEnoughRequirementsToBeVisible, the last check of IsTechAvailableForResearch.
static function AddTechs(XComGameState_HeadquartersXCom XComHQ, out array<string> Lines, out int Count)
{
	local XComGameState_Tech Tech;
	local X2TechTemplate T;
	local array<StrategyCostScalar> Scalars;
	local string Kind, Head;
	local float Discount;
	local bool bShadowChamber, bProvingGround, bVisible;

	bShadowChamber = XComHQ.GetFacilityByName('ShadowChamber') != none;
	bProvingGround = XComHQ.GetFacilityByName('ProvingGround') != none;

	foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Tech', Tech)
	{
		T = Tech.GetMyTemplate();
		if (T == none || T.bBreakthrough || Tech.bBreakthrough || Tech.bBlocked || Tech.ShouldTechBeHidden())
			continue;

		bVisible = XComHQ.MeetsEnoughRequirementsToBeVisible(T.Requirements, T.AlternateRequirements);
		if (T.bProvingGround)
		{
			Kind = "pg";
			Scalars = XComHQ.ProvingGroundCostScalars;
			Discount = XComHQ.ProvingGroundPercentDiscount;
			bVisible = bVisible && bProvingGround;
		}
		else
		{
			Kind = T.bShadowProject ? "shadow" : "lab";
			Scalars = XComHQ.ResearchCostScalars;
			Discount = 0;
			if (T.bShadowProject)
				bVisible = bVisible && bShadowChamber;
		}

		Head = "|kind=" $ Kind $ "|pj=" $ class'XSE_Exporter'.static.Esc(Tech.GetDisplayName()) $ "|pj_t=" $ T.DataName;
		if (T.bRepeatable)
		{
			AddRepeat(XComHQ, Lines, Count, Head, bVisible, T.Requirements, T.AlternateRequirements, T.Cost, Scalars, Discount);
			continue;
		}

		// Done, or in progress, paused or queued (the Proving Ground queue is in XComHQ.Projects too)
		if (XComHQ.TechIsResearched(Tech.GetReference()) || XComHQ.IsTechCurrentlyBeingResearched(Tech))
			continue;
		AddOneTime(XComHQ, Lines, Count, Head, bVisible, T.Requirements, T.AlternateRequirements, T.Cost, Scalars, Discount,
			(T.bAutopsy ? "|autopsy=1" : "") $ (Tech.bInspired ? "|inspired=1" : ""));
	}
}

//---------------------------------------------------------------------------------------
// Items that Engineering builds. Same filter as X2ItemTemplateManager.GetBuildableItemTemplates
// without its visibility check, which becomes "visible", and only categories that have a tab on
// the Build Items screen (XSE_Exporter.GetBuildTab). Hidden or obsolete items (HideIfResearched,
// HideIfPurchased) and blocked items not unlocked yet are skipped.
// One-time items (bOneTimeBuild, mostly schematics) are PJ kind=schematic, skipped once owned or
// being built. Other items are PJ_REPEAT kind=item.
static function AddItems(XComGameState_HeadquartersXCom XComHQ, out array<string> Lines, out int Count)
{
	local X2ItemTemplateManager ItemMgr;
	local X2DataTemplate DataTemplate;
	local X2ItemTemplate T;
	local string Head;
	local float EngBonus;
	local bool bVisible;

	ItemMgr = class'X2ItemTemplateManager'.static.GetItemTemplateManager();
	foreach ItemMgr.IterateTemplates(DataTemplate, none)
	{
		T = X2ItemTemplate(DataTemplate);
		if (T == none || !T.CanBeBuilt || class'XSE_Exporter'.static.GetBuildTab(ItemMgr, T) == "")
			continue;
		if (T.bBlocked && XComHQ.UnlockedItems.Find(T.DataName) == INDEX_NONE)
			continue;
		if (XComHQ.IsTechResearched(T.HideIfResearched) || XComHQ.HasItemByName(T.HideIfPurchased))
			continue;

		bVisible = XComHQ.MeetsEnoughRequirementsToBeVisible(T.Requirements, T.AlternateRequirements);
		EngBonus = class'UIUtilities_Strategy'.static.GetEngineeringDiscount(T.Requirements.RequiredEngineeringScore);
		if (T.bOneTimeBuild)
		{
			if (XComHQ.HasItem(T) || XComHQ.GetNumItemBeingBuilt(T) > 0)
				continue;
			Head = "|kind=schematic";
		}
		else
		{
			Head = "|kind=item";
		}
		Head $= "|pj=" $ class'XSE_Exporter'.static.Esc(class'XSE_Exporter'.static.CleanItemName(T.GetItemFriendlyName())) $ "|pj_t=" $ T.DataName;

		if (T.bOneTimeBuild)
			AddOneTime(XComHQ, Lines, Count, Head, bVisible, T.Requirements, T.AlternateRequirements, T.Cost, XComHQ.ItemBuildCostScalars, EngBonus, "");
		else
			AddRepeat(XComHQ, Lines, Count, Head, bVisible, T.Requirements, T.AlternateRequirements, T.Cost, XComHQ.ItemBuildCostScalars, EngBonus);
	}
}

//---------------------------------------------------------------------------------------
// Facilities, as X2StrategyElementTemplateManager.GetBuildableFacilityTemplates filters them:
// unique facilities drop out once built or being built (PJ kind=facility); the others can be
// built again and again (PJ_REPEAT kind=facility). Core facilities are never built.
static function AddFacilities(XComGameState_HeadquartersXCom XComHQ, out array<string> Lines, out int Count)
{
	local array<X2StrategyElementTemplate> Templates;
	local X2StrategyElementTemplate Template;
	local X2FacilityTemplate FT;
	local array<StrategyRequirement> NoAlternates;
	local string Head;
	local bool bVisible;

	NoAlternates.Length = 0;
	Templates = class'X2StrategyElementTemplateManager'.static.GetStrategyElementTemplateManager().GetAllTemplatesOfClass(class'X2FacilityTemplate');
	foreach Templates(Template)
	{
		FT = X2FacilityTemplate(Template);
		if (FT == none || FT.bIsCoreFacility)
			continue;
		if (FT.bIsUniqueFacility && (XComHQ.HasFacility(FT) || XComHQ.IsBuildingFacility(FT)))
			continue;
		bVisible = XComHQ.MeetsEnoughRequirementsToBeVisible(FT.Requirements);
		Head = "|kind=facility|pj=" $ class'XSE_Exporter'.static.Esc(FT.DisplayName) $ "|pj_t=" $ FT.DataName;
		if (FT.bIsUniqueFacility)
			AddOneTime(XComHQ, Lines, Count, Head, bVisible, FT.Requirements, NoAlternates, FT.Cost,
				XComHQ.FacilityBuildCostScalars, XComHQ.GetPendingFacilityDiscountPercent(FT.DataName), "");
		else
			AddRepeat(XComHQ, Lines, Count, Head, bVisible, FT.Requirements, NoAlternates, FT.Cost,
				XComHQ.FacilityBuildCostScalars, XComHQ.GetPendingFacilityDiscountPercent(FT.DataName));
	}
}

//---------------------------------------------------------------------------------------
// Facility upgrades from each facility template's Upgrades, without bHidden ones, as
// XComGameState_FacilityXCom.GetBuildableUpgrades filters them.
// Upgrades of a unique facility are PJ kind=upgrade with fac_t and fac_built. They drop out when
// the facility has MaxBuild of them or one is being built. visible needs the facility built.
// Upgrades of a non-unique facility (power relay, resistance comms) go per facility, so they are
// PJ_REPEAT kind=upgrade; visible when at least one such facility is built.
static function AddUpgrades(XComGameState_HeadquartersXCom XComHQ, out array<string> Lines, out int Count)
{
	local X2StrategyElementTemplateManager StratMgr;
	local array<X2StrategyElementTemplate> Templates;
	local X2StrategyElementTemplate Template;
	local X2FacilityTemplate FT;
	local X2FacilityUpgradeTemplate UT;
	local array<StrategyRequirement> NoAlternates;
	local name UpgradeName;
	local string Head;
	local bool bBuilt, bVisible;

	NoAlternates.Length = 0;
	StratMgr = class'X2StrategyElementTemplateManager'.static.GetStrategyElementTemplateManager();
	Templates = StratMgr.GetAllTemplatesOfClass(class'X2FacilityTemplate');
	foreach Templates(Template)
	{
		FT = X2FacilityTemplate(Template);
		if (FT == none)
			continue;
		bBuilt = XComHQ.HasFacility(FT);
		foreach FT.Upgrades(UpgradeName)
		{
			UT = X2FacilityUpgradeTemplate(StratMgr.FindStrategyElementTemplate(UpgradeName));
			if (UT == none || UT.bHidden)
				continue;
			bVisible = bBuilt && XComHQ.MeetsEnoughRequirementsToBeVisible(UT.Requirements);
			Head = "|kind=upgrade|pj=" $ class'XSE_Exporter'.static.Esc(UT.DisplayName) $ "|pj_t=" $ UT.DataName;
			if (!FT.bIsUniqueFacility)
			{
				AddRepeat(XComHQ, Lines, Count, Head, bVisible, UT.Requirements, NoAlternates, UT.Cost,
					XComHQ.FacilityUpgradeCostScalars, XComHQ.GetPendingFacilityDiscountPercent(UT.DataName));
				continue;
			}
			if (CountInstalledUpgrades(XComHQ, FT.DataName, UT.DataName) >= Max(UT.MaxBuild, 1) || IsUpgradeBeingBuilt(XComHQ, UT.DataName))
				continue;
			AddOneTime(XComHQ, Lines, Count, Head, bVisible, UT.Requirements, NoAlternates, UT.Cost,
				XComHQ.FacilityUpgradeCostScalars, XComHQ.GetPendingFacilityDiscountPercent(UT.DataName),
				"|fac=" $ class'XSE_Exporter'.static.Esc(FT.DisplayName) $ "|fac_t=" $ FT.DataName $ "|fac_built=" $ (bBuilt ? "1" : "0"));
		}
	}
}

// Upgrades of this name installed on the HQ's facilities of this template.
static function int CountInstalledUpgrades(XComGameState_HeadquartersXCom XComHQ, name FacilityName, name UpgradeName)
{
	local XComGameStateHistory History;
	local XComGameState_FacilityXCom Facility;
	local XComGameState_FacilityUpgrade UpState;
	local StateObjectReference FacRef, UpRef;
	local int Num;

	History = `XCOMHISTORY;
	foreach XComHQ.Facilities(FacRef)
	{
		Facility = XComGameState_FacilityXCom(History.GetGameStateForObjectID(FacRef.ObjectID));
		if (Facility == none || Facility.GetMyTemplateName() != FacilityName)
			continue;
		foreach Facility.Upgrades(UpRef)
		{
			UpState = XComGameState_FacilityUpgrade(History.GetGameStateForObjectID(UpRef.ObjectID));
			if (UpState != none && UpState.GetMyTemplateName() == UpgradeName)
				Num++;
		}
	}
	return Num;
}

static function bool IsUpgradeBeingBuilt(XComGameState_HeadquartersXCom XComHQ, name UpgradeName)
{
	local XComGameStateHistory History;
	local XComGameState_HeadquartersProjectUpgradeFacility UpProj;
	local XComGameState_FacilityUpgrade UpState;
	local StateObjectReference Ref;

	History = `XCOMHISTORY;
	foreach XComHQ.Projects(Ref)
	{
		UpProj = XComGameState_HeadquartersProjectUpgradeFacility(History.GetGameStateForObjectID(Ref.ObjectID));
		if (UpProj == none)
			continue;
		UpState = XComGameState_FacilityUpgrade(History.GetGameStateForObjectID(UpProj.ProjectFocus.ObjectID));
		if (UpState != none && UpState.GetMyTemplateName() == UpgradeName)
			return true;
	}
	return false;
}

//---------------------------------------------------------------------------------------
// Line builders
//---------------------------------------------------------------------------------------

// One PJ line, then its PJ_ALT lines. Head is "|kind=..|pj=..|pj_t=..".
static function AddOneTime(XComGameState_HeadquartersXCom XComHQ, out array<string> Lines, out int Count, string Head, bool bVisible,
	StrategyRequirement Req, array<StrategyRequirement> Alternates, StrategyCost Cost, array<StrategyCostScalar> Scalars, float Discount, string Extra)
{
	local bool bMeets;
	local string S, TemplateName;
	local int i;

	bMeets = MeetsAny(XComHQ, Req, Alternates);
	S = "PJ" $ Head;
	S $= "|visible=" $ (bVisible ? "1" : "0");
	S $= CostListFields(XComHQ, Cost, Scalars, Discount);
	S $= "|meets_req=" $ (bMeets ? "1" : "0");
	if (!bMeets)
		S $= "|unmet=" $ UnmetCategories(XComHQ, Req);
	S $= RequirementFields(Req);
	S $= Extra;
	Lines.AddItem(S);
	Count++;

	// pj_t of the PJ line, for the PJ_ALT lines
	TemplateName = Mid(Head, InStr(Head, "|pj_t=") + 6);
	for (i = 0; i < Alternates.Length; i++)
	{
		S = "PJ_ALT|pj_t=" $ TemplateName $ "|i=" $ i;
		S $= NameList("req_tech", Alternates[i].RequiredTechs, "strategy");
		S $= NameList("req_item", Alternates[i].RequiredItems, "item");
		S $= "|meets=" $ (XComHQ.MeetsAllStrategyRequirements(Alternates[i]) ? "1" : "0");
		Lines.AddItem(S);
	}
}

// One PJ_REPEAT line. Head is "|kind=..|pj=..|pj_t=..".
static function AddRepeat(XComGameState_HeadquartersXCom XComHQ, out array<string> Lines, out int Count, string Head, bool bVisible,
	StrategyRequirement Req, array<StrategyRequirement> Alternates, StrategyCost Cost, array<StrategyCostScalar> Scalars, float Discount)
{
	local string S;

	S = "PJ_REPEAT" $ Head;
	S $= CostListFields(XComHQ, Cost, Scalars, Discount);
	S $= "|meets_req=" $ (MeetsAny(XComHQ, Req, Alternates) ? "1" : "0");
	S $= "|visible=" $ (bVisible ? "1" : "0");
	Lines.AddItem(S);
	Count++;
}

// The requirements are met, by the main set or an alternative one (as MeetsRequirmentsAndCanAffordCost).
static function bool MeetsAny(XComGameState_HeadquartersXCom XComHQ, StrategyRequirement Req, array<StrategyRequirement> Alternates)
{
	local StrategyRequirement Alt;

	if (XComHQ.MeetsAllStrategyRequirements(Req))
		return true;
	foreach Alternates(Alt)
	{
		if (XComHQ.MeetsAllStrategyRequirements(Alt))
			return true;
	}
	return false;
}

// The categories of the main requirement set that are not met, comma-separated, in the order of
// MeetsAllStrategyRequirements. Each check is the same public Meets* function it calls.
// item covers RequiredItems / AlternateRequiredItems and RequiredItemQuantities.
// A rank-and-class combination (RequiredSoldierRankClassCombo) that fails gives "rank,class".
static function string UnmetCategories(XComGameState_HeadquartersXCom XComHQ, StrategyRequirement Req)
{
	local string S;

	if (!XComHQ.MeetsTechRequirements(Req.RequiredTechs))
		S $= ",tech";
	if (!(XComHQ.MeetsItemRequirements(Req.RequiredItems) || XComHQ.MeetsItemRequirements(Req.AlternateRequiredItems, true))
		|| !XComHQ.MeetsItemQuantityRequirements(Req.RequiredItemQuantities))
		S $= ",item";
	if (!XComHQ.MeetsEquipmentRequirements(Req.RequiredEquipment, Req.bDontRequireAllEquipment))
		S $= ",equip";
	if (!XComHQ.MeetsFacilityRequirements(Req.RequiredFacilities))
		S $= ",facility";
	if (!XComHQ.MeetsUpgradeRequirements(Req.RequiredUpgrades))
		S $= ",upgrade";
	if (!XComHQ.MeetsObjectiveRequirements(Req.RequiredObjectives))
		S $= ",objective";
	if (!XComHQ.MeetsScienceGates(Req.RequiredScienceScore))
		S $= ",science";
	if (!XComHQ.MeetsEngineeringGates(Req.RequiredEngineeringScore))
		S $= ",engineering";
	if (Req.RequiredSoldierRankClassCombo)
	{
		if (!XComHQ.MeetsSoldierRankClassCombo(Req.RequiredHighestSoldierRank, Req.RequiredSoldierClass))
			S $= ",rank,class";
	}
	else
	{
		if (!XComHQ.MeetsSoldierRankGates(Req.RequiredHighestSoldierRank))
			S $= ",rank";
		if (!XComHQ.MeetsSoldierClassGates(Req.RequiredSoldierClass))
			S $= ",class";
	}
	if (!XComHQ.MeetsSpecialRequirements(Req.SpecialRequirementsFn))
		S $= ",special";
	return Mid(S, 1);
}

// The main requirement set as display-name and template-name lists, and numbers. Empty parts are left out.
static function string RequirementFields(StrategyRequirement Req)
{
	local ArtifactCost Qty;
	local string S, Quantities, QuantityNames, Fn;

	S $= NameList("req_tech", Req.RequiredTechs, "strategy");
	S $= NameList("req_item", Req.RequiredItems, "item");
	S $= NameList("req_item_alt", Req.AlternateRequiredItems, "item");
	foreach Req.RequiredItemQuantities(Qty)
	{
		QuantityNames $= (Quantities == "" ? "" : ",") $ class'XSE_Exporter'.static.Esc(DisplayName("item", Qty.ItemTemplateName)) $ ":" $ Qty.Quantity;
		Quantities $= (Quantities == "" ? "" : ",") $ Qty.ItemTemplateName $ ":" $ Qty.Quantity;
	}
	if (Quantities != "")
		S $= "|req_qty=" $ QuantityNames $ "|req_qty_t=" $ Quantities;
	S $= NameList("req_equip", Req.RequiredEquipment, "item");
	if (Req.RequiredEquipment.Length > 0 && Req.bDontRequireAllEquipment)
		S $= "|equip_any=1";
	S $= NameList("req_fac", Req.RequiredFacilities, "strategy");
	S $= NameList("req_upg", Req.RequiredUpgrades, "strategy");
	S $= NameList("req_obj", Req.RequiredObjectives, "strategy");
	if (Req.RequiredScienceScore > 0)
		S $= "|req_sci=" $ Req.RequiredScienceScore;
	if (Req.RequiredEngineeringScore > 0)
		S $= "|req_eng=" $ Req.RequiredEngineeringScore;
	if (Req.RequiredHighestSoldierRank > 0)
		S $= "|req_rank=" $ Req.RequiredHighestSoldierRank;
	if (Req.RequiredSoldierClass != '')
		S $= "|req_class=" $ class'XSE_Exporter'.static.Esc(DisplayName("class", Req.RequiredSoldierClass)) $ "|req_class_t=" $ Req.RequiredSoldierClass;
	if (Req.SpecialRequirementsFn != none)
	{
		S $= "|special=1";
		// The game shows no text for this requirement; the function's name is all there is to read.
		// string() of a delegate gives "<object>.<function>" (as the AI behavior trees log theirs);
		// only the function name is kept.
		Fn = string(Req.SpecialRequirementsFn);
		Fn = Mid(Fn, InStr(Fn, ".", true) + 1);
		if (Fn != "" && Fn != "None")
			S $= "|special_fn=" $ class'XSE_Exporter'.static.Esc(Fn);
	}
	return S;
}

// "|cost_t=Supplies:30,AlienAlloy:5|cost_n=Supplies,Alien Alloys": cost_t as XSE_Exporter.CostTemplates writes
// it, cost_n the display names in the same order (no cost_n for an empty cost). Names as
// GetStrategyReqString names items (GetResourceDisplayName with quantity 1).
// GetScaledStrategyCost only returns a modified copy of the cost.
static function string CostListFields(XComGameState_HeadquartersXCom XComHQ, StrategyCost Cost, array<StrategyCostScalar> Scalars, float Discount)
{
	local StrategyCost Scaled;
	local ArtifactCost C;
	local array<name> Names;
	local string S;

	S = "|cost_t=" $ class'XSE_Exporter'.static.CostTemplates(XComHQ, Cost, Scalars, Discount);
	Scaled = XComHQ.GetScaledStrategyCost(Cost, Scalars, Discount);
	foreach Scaled.ArtifactCosts(C)
		Names.AddItem(C.ItemTemplateName);
	foreach Scaled.ResourceCosts(C)
		Names.AddItem(C.ItemTemplateName);
	if (Names.Length > 0)
		S $= "|cost_n=" $ DisplayNames(Names, "item");
	return S;
}

// "|key=<display names>|key_t=<template names>" for a non-empty list, else "".
// Kind is "item", "class" or "strategy" (techs, facilities, upgrades, objectives), see DisplayName.
static function string NameList(string Key, array<name> Names, string Kind)
{
	if (Names.Length == 0)
		return "";
	return "|" $ Key $ "=" $ DisplayNames(Names, Kind) $ "|" $ Key $ "_t=" $ class'XSE_Exporter'.static.JoinNames(Names);
}

// The display names of Names, escaped, comma-separated, in the same order. A name not found is empty.
static function string DisplayNames(array<name> Names, string Kind)
{
	local string S;
	local int i;

	for (i = 0; i < Names.Length; i++)
		S $= (i == 0 ? "" : ",") $ class'XSE_Exporter'.static.Esc(DisplayName(Kind, Names[i]));
	return S;
}

// The display name of one template, as the game's requirement and cost texts name it:
// - item: GetItemFriendlyName() with no item state, which is the localized FriendlyName
//   (UIUtilities_Strategy.GetResourceDisplayName with quantity 1);
// - class: X2SoldierClassTemplate.DisplayName (GetReqString);
// - strategy: X2TechTemplate.DisplayName (GetTechReqString), X2FacilityTemplate.DisplayName,
//   X2FacilityUpgradeTemplate.DisplayName, X2ObjectiveTemplate.Title. The requirement text shows only
//   "objectives not met" (m_strObjectiveReqsNotMet) for objectives; Title is the name the objective
//   list shows (XComGameState_Objective.GetObjectiveString without a GetDisplayStringFn), empty for
//   objectives the player never sees.
// "" when the template is not found.
static function string DisplayName(string Kind, name TemplateName)
{
	local X2ItemTemplate Item;
	local X2SoldierClassTemplate ClassTemplate;
	local X2StrategyElementTemplate T;

	if (Kind == "item")
	{
		Item = class'X2ItemTemplateManager'.static.GetItemTemplateManager().FindItemTemplate(TemplateName);
		return Item != none ? class'XSE_Exporter'.static.CleanItemName(Item.GetItemFriendlyName()) : "";
	}
	if (Kind == "class")
	{
		ClassTemplate = class'X2SoldierClassTemplateManager'.static.GetSoldierClassTemplateManager().FindSoldierClassTemplate(TemplateName);
		return ClassTemplate != none ? ClassTemplate.DisplayName : "";
	}
	T = class'X2StrategyElementTemplateManager'.static.GetStrategyElementTemplateManager().FindStrategyElementTemplate(TemplateName);
	if (X2TechTemplate(T) != none)
		return X2TechTemplate(T).DisplayName;
	if (X2FacilityTemplate(T) != none)
		return X2FacilityTemplate(T).DisplayName;
	if (X2FacilityUpgradeTemplate(T) != none)
		return X2FacilityUpgradeTemplate(T).DisplayName;
	if (X2ObjectiveTemplate(T) != none)
		return X2ObjectiveTemplate(T).Title;
	return "";
}
