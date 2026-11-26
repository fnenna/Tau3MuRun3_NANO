import FWCore.ParameterSet.Config as cms
from PhysicsTools.NanoAOD.common_cff import *
from PhysicsTools.NanoAOD.simpleGenParticleFlatTableProducer_cfi import simpleGenParticleFlatTableProducer
from PhysicsTools.NanoAOD.muons_cff import muonTable
from PhysicsTools.NanoAOD.globalVariablesTableProducer_cfi import globalVariablesTableProducer
from PhysicsTools.NanoAOD.globals_cff import beamSpotTable
from PhysicsTools.NanoAOD.genparticles_cff import genParticleTable
from PhysicsTools.NanoAOD.genWeightsTable_cfi import genWeightsTable


# --- 0. TRIGGER PATHS ---

HLT_path_list = cms.vstring(
        "HLT_DoubleMu3_Trk_Tau3mu", 
        "HLT_DoubleMu3_TkMu_DsTau3Mu_v", 
        "HLT_DoubleMu3_Trk_Tau3mu_NoL1Mass_v", 
        "HLT_DoubleMu4_3_LowMass_v", 
        "HLT_DoubleMu4_LowMass_Displaced_v"
    )

L1_path_list = cms.vstring(
            # --- seeds of HLT_DoubleMu4_3_LowMass_v (2024 menu, eras C-I) ---
            "L1_DoubleMu0er1p4_SQ_OS_dR_Max1p4",       # always PS 1
            "L1_DoubleMu4er2p0_SQ_OS_dR_Max1p6",       # always PS 1
            "L1_DoubleMu4p5_SQ_OS_dR_Max1p2",          # always PS 1
            "L1_DoubleMu0er1p5_SQ_OS_dR_Max1p4",       # off at the start of the fill
            "L1_DoubleMu4_SQ_OS_dR_Max1p2",            # off at the start of the fill
            "L1_DoubleMu3er2p0_SQ_OS_dR_Max1p6",       # off at the start of the fill
            "L1_DoubleMu0er2p0_SQ_OS_dEta_Max1p5",     # PS 100, PS 1 at the end of the fill
            "L1_DoubleMu0er2p0_SQ_OS_dEta_Max1p6",     # PS 100
            "L1_DoubleMu0er1p4_SQ_OS_dEta_Max1p2",     # PS 1000
            "L1_DoubleMu0er1p5_SQ_OS_dEta_Max1p2",     # off
            "L1_DoubleMu0er1p4_OQ_OS_dEta_Max1p6",     # off
            "L1_DoubleMu5_SQ_OS_dR_Max1p6",            # off
            # --- additional seeds of HLT_DoubleMu3_Trk_Tau3mu_v ---
            "L1_TripleMu_3SQ_2p5SQ_0_OS_Mass_Max12",
            "L1_TripleMu_4SQ_2p5SQ_0_OS_Mass_Max12",
            "L1_TripleMu_5SQ_3SQ_0_DoubleMu_5_3_SQ_OS_Mass_Max9",
            "L1_TripleMu_5SQ_3SQ_0OQ_DoubleMu_5_3_SQ_OS_Mass_Max9",
            # --- seeds already present (other years) ---
            "L1_TripleMu_2SQ_1p5SQ_0OQ_Mass_Max12",
            "L1_TripleMu_3SQ_2p5SQ_0OQ_Mass_Max12"
        )

# --- 1. EVENT FILTERS (HLT & SKIMMING) ---
def setupTau3Mu(process, isMC):
    # HLT Filter: Select events passing specific trigger paths
    process.hltFilter = cms.EDFilter("HLTHighLevel",
        HLTPaths = cms.vstring([path + "*" for path in HLT_path_list]),
        throw = cms.bool(False)
    )

    # Muon selection for the Triplet
    process.selectedMuons = cms.EDFilter("PATMuonSelector",
        src = cms.InputTag("slimmedMuons"),
        cut = cms.string("pt > 2.0 && abs(eta) < 2.4 && (innerTrack().isNonnull) && (charge!=0) && (innerTrack().hitPattern().numberOfValidPixelHits()>0)"),
        filter = cms.bool(True)
    )

    # Preliminary Filter: Events must have at least 3 muons passing cuts
    process.threeMuonsFilter = cms.EDFilter("CandViewCountFilter",
        src       = cms.InputTag("selectedMuons"),
        minNumber = cms.uint32(3)
    )

    # Technical Skim: Combiner for 3 Muons (Charge Requirement)
    process.ThreeMuonsCand = cms.EDProducer("CandViewShallowCloneCombiner",
        checkCharge = cms.bool(False),
        cut = cms.string('(abs(charge)==1)'), # Require total charge |Q| = 1
        decay = cms.string("selectedMuons selectedMuons selectedMuons")
    ) 

    process.ThreeMuonsCandFilter = cms.EDFilter("CandViewCountFilter",
        src = cms.InputTag("ThreeMuonsCand"),
        minNumber = cms.uint32(1)
    )

    # --- 2. MONTE CARLO MODULES (Conditional on isMC) ---

    if isMC:
        # Filter GenParticles to keep only Taus and their Muon daughters
        process.myFinalGenParticles = cms.EDProducer("GenParticlePruner",
            src = cms.InputTag("prunedGenParticles"),
            select = cms.vstring(
                "drop *",
                "keep abs(pdgId)==11 | abs(pdgId)==12 | abs(pdgId)==13 | abs(pdgId)==14 | abs(pdgId)==15 | abs(pdgId)==16 | abs(pdgId)==23 | abs(pdgId)==24 | abs(pdgId)==113 | abs(pdgId)==211 | abs(pdgId)==221 | abs(pdgId)==223 | abs(pdgId)==321 | abs(pdgId)==331 | abs(pdgId)==333 | (abs(pdgId)>=400 && abs(pdgId)<600) | (abs(pdgId)>=4000 && abs(pdgId)<6000) | (abs(pdgId)>10000 && abs(pdgId)<30000)"  # leptons, W/Z, light resonances (rho, eta, omega, eta', phi), pi/K, all charm and beauty hadrons (also excited states)
            )
        )

        # Gen Isolation calculation
        process.myGenIso = cms.EDProducer("GenPartIsoProducer",
            genPart = cms.InputTag("myFinalGenParticles"),
            packedGenPart = cms.InputTag("packedGenParticles"),
            additionalPdgId = cms.int32(22),
        )

        # Reco-to-Gen Matching: Match selected muons to gen-level muons
        process.muonGenMatch = cms.EDProducer("MCMatcher",
            src         = cms.InputTag("selectedMuons"),
            matched     = cms.InputTag("myFinalGenParticles"),
            mcPdgId     = cms.vint32(13),
            mcStatus    = cms.vint32(1),
            checkCharge = cms.bool(True),
            maxDPtRel   = cms.double(0.5),
            maxDeltaR   = cms.double(0.3),
            resolveAmbiguities    = cms.bool(True),
            resolveByMatchQuality = cms.bool(True),
        )

        # Embed matching info into muons
        process.muonsWithMatch = cms.EDProducer("MuonMatchEmbedder",
            src      = cms.InputTag("selectedMuons"),
            matching = cms.InputTag("muonGenMatch")
        )

    # --- 3. CANDIDATE BUILDING & TREE CONSTRUCTION ---

    # Define muon source based on MC/Data
    muonSrc = cms.InputTag("muonsWithMatch") if isMC else cms.InputTag("selectedMuons")

    # Tau3Mu Signal Builder
    process.tau3muBuilder = cms.EDProducer("Tau3MuBuilder",
        src = muonSrc,
        vertices = cms.InputTag("offlineSlimmedPrimaryVerticesWithBS"),
        candidates = cms.InputTag("packedPFCandidates"),
        beamSpot = cms.InputTag("offlineBeamSpot"),
        genParticles = cms.InputTag("myFinalGenParticles"),
    )

    # BPH Muon Selector for Trigger Matching
    process.muonBPH = cms.EDProducer("MuonTriggerSelector",
        muonCollection = muonSrc,
        bits           = cms.InputTag("TriggerResults", "", "HLT"),
        prescales      = cms.InputTag("patTrigger"),
        objects        = cms.InputTag("slimmedPatTrigger"),
        maxdR_matching = cms.double(0.3),
        muonSelection  = cms.string("pt > 2.0"), 
        HLTPaths       = HLT_path_list,
    )

    # --- 4. FLAT TABLES DEFINITION (NanoAOD Output) ---

    # Tau3Mu Table: Stores triplet properties and vertex mass
    process.tau3muTable = cms.EDProducer("MySimpleCompositeCandidateFlatTableProducer",
        src = cms.InputTag("tau3muBuilder"),
        name = cms.string("Tau3Mu"),
        doc = cms.string("Tau to 3Mu candidates"),
        variables = cms.PSet(
        pt      = Var("pt", float),
        eta     = Var("eta", float),
        phi     = Var("phi", float),
        charge  = Var("charge", int),

        mu1_idx = Var("userInt('mu1_idx')", int),
        mu2_idx = Var("userInt('mu2_idx')", int),
        mu3_idx  = Var("userInt('mu3_idx')", int),
        
        # Vertex Info
        mass    = Var("userFloat('sv_mass')", float, doc="Fitted invariant mass"),
        prob    = Var("userFloat('sv_prob')", float, doc="SV fit probability"),
        chi2    = Var("userFloat('sv_chi2')", float),
        ndof    = Var("userFloat('sv_ndof')", float),
        massReso = Var("userFloat('sigma_m')", float, doc="Resolution on the invariant mass"),
        
        # Vertex Positions
        sv_x    = Var("userFloat('sv_x')", float),
        sv_y    = Var("userFloat('sv_y')", float),
        sv_z    = Var("userFloat('sv_z')", float),
        pv_x    = Var("userFloat('pv_x')", float),
        pv_y    = Var("userFloat('pv_y')", float),
        pv_z    = Var("userFloat('pv_z')", float),
        
        # Flight Distance & Displacement
        flightDist    = Var("userFloat('flightDist')", float),
        flightDistErr = Var("userFloat('flightDistErr')", float),
        flightDistSig = Var("userFloat('flightDistSig')", float),
        flightDistXY = Var("userFloat('flightDistXY')", float),
        flightDistXYErr = Var("userFloat('flightDistXYErr')", float),
        flightDistXYSig = Var("userFloat('flightDistXYSig')", float),
        flightDistBS = Var("userFloat('flightDistBS')", float),
        flightDistBSErr = Var("userFloat('flightDistBSErr')", float),
        flightDistBSSig = Var("userFloat('flightDistBSSig')", float),
        
        # Refitted Kinematics (SV fit)
        refit_mu1_pt = Var("userFloat('refit_mu1_pt')", float),
        refit_mu2_pt = Var("userFloat('refit_mu2_pt')", float),
        refit_mu3_pt  = Var("userFloat('refit_mu3_pt')", float),
        refit_ok      = Var("userInt('refit_ok')", int, doc="1 if all three refitted tracks were found"),
        refit_mu1_eta = Var("userFloat('refit_mu1_eta')", float),
        refit_mu1_phi = Var("userFloat('refit_mu1_phi')", float),
        refit_mu2_eta = Var("userFloat('refit_mu2_eta')", float),
        refit_mu2_phi = Var("userFloat('refit_mu2_phi')", float),
        refit_mu3_eta = Var("userFloat('refit_mu3_eta')", float),
        refit_mu3_phi = Var("userFloat('refit_mu3_phi')", float),
        # Dimuon masses from the refitted tracks, full float precision (all pairs, OS or SS)
        refit_mass12  = Var("userFloat('refit_mass12')", float, doc="m(mu1,mu2) from SV-refitted tracks"),
        refit_mass13  = Var("userFloat('refit_mass13')", float, doc="m(mu1,mu3) from SV-refitted tracks"),
        refit_mass23  = Var("userFloat('refit_mass23')", float, doc="m(mu2,mu3) from SV-refitted tracks"),

        # Impact Parameters (PV refit)
        dxy_mu1 = Var("userFloat('dxy_mu1')", float),
        dxy_mu2 = Var("userFloat('dxy_mu2')", float),
        dxy_mu3  = Var("userFloat('dxy_mu3')", float),
        
        mindca_iso = Var("userFloat('mindca_iso')", float),
        rel_iso    = Var("userFloat('relative_iso')", float),

        # Track isolation with |dz(refitted PV)| < 0.2 cm (charged PF candidates, pt > 0.5 GeV, legs excluded)
        iso03_dz = Var("userFloat('iso03_dz')", float, doc="sum pt of tracks in dR<0.3 around the candidate, |dz|<0.2 cm, / candidate pt"),
        iso05_dz = Var("userFloat('iso05_dz')", float, doc="as iso03_dz with dR<0.5"),
        iso08_dz = Var("userFloat('iso08_dz')", float, doc="as iso03_dz with dR<0.8"),
        nTrk03_dz = Var("userInt('nTrk03_dz')", int, doc="number of tracks entering iso03_dz"),
        nTrk05_dz = Var("userInt('nTrk05_dz')", int, doc="number of tracks entering iso05_dz"),
        nTrk08_dz = Var("userInt('nTrk08_dz')", int, doc="number of tracks entering iso08_dz"),
        nTrkSV_dca02 = Var("userInt('nTrkSV_dca02')", int, doc="number of tracks (legs excluded) with 3D DCA to the SV < 0.02 cm"),
        nTrkSV_dca05 = Var("userInt('nTrkSV_dca05')", int, doc="number of tracks (legs excluded) with 3D DCA to the SV < 0.05 cm"),
        # Covariance matrices of the SV and of the refitted PV (cm^2)
        sv_cxx = Var("userFloat('sv_cxx')", float), sv_cyy = Var("userFloat('sv_cyy')", float), sv_czz = Var("userFloat('sv_czz')", float),
        sv_cxy = Var("userFloat('sv_cxy')", float), sv_cxz = Var("userFloat('sv_cxz')", float), sv_cyz = Var("userFloat('sv_cyz')", float),
        pv_cxx = Var("userFloat('pv_cxx')", float), pv_cyy = Var("userFloat('pv_cyy')", float), pv_czz = Var("userFloat('pv_czz')", float),
        pv_cxy = Var("userFloat('pv_cxy')", float), pv_cxz = Var("userFloat('pv_cxz')", float), pv_cyz = Var("userFloat('pv_cyz')", float),
        # Per-leg track isolation, |dz(refitted PV)| < 0.2 cm, all legs excluded, relative to the leg pt
        mu1_trkIso03_dz = Var("userFloat('mu1_trkIso03_dz')", float),
        mu1_trkIso04_dz = Var("userFloat('mu1_trkIso04_dz')", float),
        mu2_trkIso03_dz = Var("userFloat('mu2_trkIso03_dz')", float),
        mu2_trkIso04_dz = Var("userFloat('mu2_trkIso04_dz')", float),
        mu3_trkIso03_dz = Var("userFloat('mu3_trkIso03_dz')", float),
        mu3_trkIso04_dz = Var("userFloat('mu3_trkIso04_dz')", float),
        # Per-muon PF relative isolation with the other two triplet muons removed from the charged sum
        mu1_iso03_clean = Var("userFloat('mu1_iso03_clean')", float),
        mu1_iso04_clean = Var("userFloat('mu1_iso04_clean')", float),
        mu2_iso03_clean = Var("userFloat('mu2_iso03_clean')", float),
        mu2_iso04_clean = Var("userFloat('mu2_iso04_clean')", float),
        mu3_iso03_clean = Var("userFloat('mu3_iso03_clean')", float),
        mu3_iso04_clean = Var("userFloat('mu3_iso04_clean')", float),
        cosPointingAngle = Var("userFloat('cosPointingAngle')", float),
        pointingAngle = Var("userFloat('pointingAngle')", float),

        # High Purity Flags
        mu1_hp = Var("userInt('mu1_innerTrk_hp')", int),
        mu2_hp = Var("userInt('mu2_innerTrk_hp')", int),
        mu3_hp  = Var("userInt('mu3_innerTrk_hp')", int),

        mu1_match1_dX = Var("userFloat('mu1_match1_dX')", float),
        mu1_match1_pullX = Var("userFloat('mu1_match1_pullX')", float),
        mu2_match1_dX = Var("userFloat('mu2_match1_dX')", float),
        mu2_match1_pullX = Var("userFloat('mu2_match1_pullX')", float),
        mu3_match1_dX = Var("userFloat('mu3_match1_dX')", float),
        mu3_match1_pullX = Var("userFloat('mu3_match1_pullX')", float),

        mu1_match2_dX = Var("userFloat('mu1_match2_dX')", float),
        mu1_match2_pullX = Var("userFloat('mu1_match2_pullX')", float),
        mu2_match2_dX = Var("userFloat('mu2_match2_dX')", float),
        mu2_match2_pullX = Var("userFloat('mu2_match2_pullX')", float),
        mu3_match2_dX = Var("userFloat('mu3_match2_dX')", float),
        mu3_match2_pullX = Var("userFloat('mu3_match2_pullX')", float),

        isVetoResonance = Var("userInt('isVetoResonance')", int),
        diMuVtxFit_bestProb = Var("userFloat('diMuVtxFit_bestProb')", float),
        diMuVtxFit_bestMass = Var("userFloat('diMuVtxFit_bestMass')", float),

        dr12 = Var("userFloat('dr12')", float),
        dr23 = Var("userFloat('dr23')", float),
        dr13 = Var("userFloat('dr13')", float),
        dr_max = Var("userFloat('dr_max')", float),
        dz12 = Var("userFloat('dz12')", float),
        dz23 = Var("userFloat('dz23')", float),
        dz13 = Var("userFloat('dz13')", float),
        dz_max = Var("userFloat('dz_max')", float),
        d0 = Var("userFloat('d0')", float),
        d0_sig = Var("userFloat('d0_sig')", float),
        d0max_sig = Var("userFloat('d0max_sig')", float)
        )
    )

    # Muon Table: BPH specialized Muons
    process.TrgMatchMuonTable = cms.EDProducer("SimplePATMuonFlatTableProducer",
        src  = cms.InputTag("muonBPH", "SelectedMuons"),
        name = cms.string("Muon"),
        variables = cms.PSet(
            # --- Kinematics ---
            p     = Var("p", float, precision=12),
            pt     = Var("pt", float, precision=12),
            eta    = Var("eta", float, precision=12),
            phi    = Var("phi", float, precision=12),
            mass   = Var("mass", float, precision=12),
            energy   = Var("energy", float, precision=12),
            charge = Var("charge", int),

            # --- Impact Parameters (DXY, DZ) ---
            dxy    = Var("dB('PV2D')", float, doc="dxy (with sign) wrt PV[0]", precision=12),
            dxyErr = Var("edB('PV2D')", float, doc="dxy uncertainty", precision=12),
            dz     = Var("dB('PVDZ')", float, doc="dz (with sign) wrt PV[0]", precision=12),
            dzErr  = Var("abs(edB('PVDZ'))", float, doc="dz uncertainty", precision=12),
            ip3d   = Var("abs(dB('PV3D'))", float, doc="3D impact parameter significance"),

            # --- Identification & Quality ---
            isPF     = Var("isPFMuon", bool),
            isGlobal = Var("isGlobalMuon", bool),
            isTracker= Var("isTrackerMuon", bool),
            isLoose  = Var("passed('CutBasedIdLoose')", bool),
            isMedium = Var("passed('CutBasedIdMedium')", bool),
            isSoft   = Var("passed('SoftCutBasedId')", bool),
            
            # --- Trigger & Custom ---
            isTriggering = Var("userInt('isTriggering')", bool),
            trgDR        = Var("userFloat('trgDR')", float),
            trgDPT       = Var("userFloat('trgDPT')", float),
            genPartPdgId = Var("userInt('mcMatch')" if isMC else "0", int),
            decayType = Var("userInt('genOrigin')" if isMC else "0", int, doc = "0 = no gen match, 1 = from Ds (no b ancestor), 2 = b-hadron ancestor, 3 = other, 4 = from D+ (no b ancestor)"),
            
            # --- Isolation (Standard) ---
            pfRelIso03_all = Var("(pfIsolationR03().sumChargedHadronPt + max(pfIsolationR03().sumNeutralHadronEt + pfIsolationR03().sumPhotonEt - pfIsolationR03().sumPUPt/2,0.0))/pt", float),
            pfRelIso04_all = Var("(pfIsolationR04().sumChargedHadronPt + max(pfIsolationR04().sumNeutralHadronEt + pfIsolationR04().sumPhotonEt - pfIsolationR04().sumPUPt/2,0.0))/pt", float),
            
            mvaId = Var("mvaIDValue()", float, doc="MVA Soft ID"),
            softMva = Var("softMvaValue()", float),

            # --- Additional ID / quality ---
            isTight = Var("passed('CutBasedIdTight')", bool, doc="cut-based tight ID (wrt PV[0])"),
            inTimeMuon = Var("passed('InTimeMuon')", bool, doc="muon timing compatible with the bunch crossing"),
            softMvaRun3 = Var("softMvaRun3Value()", float, doc="Run-3 soft MVA ID score (POG SFs for softMVARun3 WPs)"),
            nStations = Var("numberOfMatchedStations()", int, doc="number of matched muon stations"),
            ptErr = Var("bestTrack().ptError()", float, doc="pt uncertainty of the best track"),
            # --- Gen information (MC only; see MuonMatchEmbedder) ---
            genPartIdx = Var("userInt('genPartIdx')" if isMC else "-1", int, doc="index of the matched GenPart, -1 if none"),
            genMotherPdgId = Var("userInt('genMotherPdgId')" if isMC else "0", int, doc="pdgId of the mother of the matched gen muon"),
            genGMotherPdgId = Var("userInt('genGMotherPdgId')" if isMC else "0", int, doc="pdgId of the grandmother of the matched gen muon"),
            genHFAncestorPdgId = Var("userInt('genHFAncestorPdgId')" if isMC else "0", int, doc="pdgId of the closest charm or beauty hadron ancestor"),
            segmentCompatibility = Var("segmentCompatibility()", float),
            caloCompatibility = Var("caloCompatibility()", float),

            sumPt03 = Var("isolationR03().sumPt", float, doc="Tracker isolation sumPt in dR=0.3"),
            sumPt05 = Var("isolationR05().sumPt", float, doc="Tracker isolation sumPt in dR=0.5"),

            nTracks03 = Var("isolationR03().nTracks", int, doc="Number of tracks in dR=0.3 tracker isolation cone"),
            nTracks05 = Var("isolationR05().nTracks", int, doc="Number of tracks in dR=0.5 tracker isolation cone"),
            trkKink = Var("combinedQuality().trkKink", float),
            glbKink = Var("combinedQuality().glbKink", float),
            trkRelChi2 = Var("combinedQuality().trkRelChi2", float),
            staRelChi2 = Var("combinedQuality().staRelChi2", float),
            chi2LocalPosition = Var("combinedQuality().chi2LocalPosition", float),
            chi2LocalMomentum = Var("combinedQuality().chi2LocalMomentum", float),
            localDistance = Var("combinedQuality().localDistance", float),
            globalDeltaEtaPhi = Var("combinedQuality().globalDeltaEtaPhi", float),
            tightMatch = Var("combinedQuality().tightMatch", float),
            glbTrackProbability = Var("combinedQuality().glbTrackProbability", float),

            ## Specific Trigger path matching info
            HLT_DoubleMu3_Trk_Tau3mu = Var("userInt('HLT_DoubleMu3_Trk_Tau3mu')", int, doc="Matched to HLT_DoubleMu3_Trk_Tau3mu"),
            HLT_DoubleMu3_TkMu_DsTau3Mu_v = Var("userInt('HLT_DoubleMu3_TkMu_DsTau3Mu_v')", int, doc="Matched to HLT_DoubleMu3_TkMu_DsTau3Mu_v"),
            HLT_DoubleMu3_Trk_Tau3mu_NoL1Mass_v = Var("userInt('HLT_DoubleMu3_Trk_Tau3mu_NoL1Mass_v')", int, doc="Matched to HLT_DoubleMu3_Trk_Tau3mu_NoL1Mass_v"),
            HLT_DoubleMu4_3_LowMass_v = Var("userInt('HLT_DoubleMu4_3_LowMass_v')", int, doc="Matched to HLT_DoubleMu4_3_LowMass_v"),
            HLT_DoubleMu4_LowMass_Displaced_v = Var("userInt('HLT_DoubleMu4_LowMass_Displaced_v')", int, doc="Matched to HLT_DoubleMu4_LowMass_Displaced_v"),

            # --- Validation Flags ---
            isQValid = Var("isQualityValid()", bool, doc="Muon isQualityValid"),
            isTValid = Var("isTimeValid()", bool, doc="Muon isTimeValid"),
            isIsoValid = Var("isIsolationValid()", bool, doc="Muon isIsolationValid"),

            # --- Global Track Variables ---
            GLnormChi2 = Var("?globalTrack().isNonnull()?globalTrack().normalizedChi2():-99", float, doc="Global track normalized chi2"),
            GL_nValidMuHits = Var("?globalTrack().isNonnull()?globalTrack().hitPattern().numberOfValidMuonHits():-1", int, doc="Number of valid muon hits in global track"),

            # --- Tracker & Hit Pattern ---
            trkLayersWMeas = Var("?innerTrack().isNonnull()?innerTrack().hitPattern().trackerLayersWithMeasurement():-1", int),
            nValidTrackerHits = Var("?innerTrack().isNonnull()?innerTrack().hitPattern().numberOfValidTrackerHits():-1", int),
            nValidPixelHits = Var("?innerTrack().isNonnull()?innerTrack().hitPattern().numberOfValidPixelHits():-1", int),
            validMuonHitComb = Var("?globalTrack().isNonnull()?globalTrack().hitPattern().numberOfValidMuonHits():-1", int), # Spesso mappato così

            # --- Outer Track (Standalone Muon) ---
            outerTrk_P = Var("?outerTrack().isNonnull()?outerTrack().p():-99", float),
            outerTrk_Eta = Var("?outerTrack().isNonnull()?outerTrack().eta():-99", float),
            outerTrk_normChi2 = Var("?outerTrack().isNonnull()?outerTrack().normalizedChi2():-99", float),
            outerTrk_muStValidHits = Var("?outerTrack().isNonnull()?outerTrack().hitPattern().muonStationsWithValidHits():-1", int),

            # --- Inner Track (Tracker Track) ---
            innerTrk_P = Var("?innerTrack().isNonnull()?innerTrack().p():-99", float),
            innerTrk_Eta = Var("?innerTrack().isNonnull()?innerTrack().eta():-99", float),
            innerTrk_normChi2 = Var("?innerTrack().isNonnull()?innerTrack().normalizedChi2():-99", float),
            innerTrk_ValidFraction = Var("?innerTrack().isNonnull()?innerTrack().validFraction():-99", float),

            # --- Combined Quality & Compatibility ---
            QInnerOuter = Var("combinedQuality().updatedSta", bool), # often used as a proxy for QInnerOuter
            cQ_uS = Var("combinedQuality().updatedSta", bool),
            cQ_tK = Var("combinedQuality().trkKink", float),
            cQ_gK = Var("combinedQuality().glbKink", float),
            cQ_tRChi2 = Var("combinedQuality().trkRelChi2", float),
            cQ_sRChi2 = Var("combinedQuality().staRelChi2", float),
            cQ_Chi2LP = Var("combinedQuality().chi2LocalPosition", float),
            cQ_Chi2LM = Var("combinedQuality().chi2LocalMomentum", float),
            cQ_lD = Var("combinedQuality().localDistance", float),
            cQ_gDEP = Var("combinedQuality().globalDeltaEtaPhi", float),
            cQ_tM = Var("combinedQuality().tightMatch", bool),
            cQ_gTP = Var("combinedQuality().glbTrackProbability", float),
            
            segmComp = Var("segmentCompatibility()", float),
            caloComp = Var("caloCompatibility()", float),
        )
    )

    # --- Track Table: Stores comprehensive track parameters for PFCandidates ---
    process.trackTable = cms.EDProducer("MySimplePFCandidateFlatTableProducer",
        src = cms.InputTag("packedPFCandidates"),
        cut = cms.string("pt > 2.5 && abs(eta) < 2.4 && hasTrackDetails()"), 
        name = cms.string("Track"),
        variables = cms.PSet(
            # Kinematics
            pt     = Var("pt", float, precision=12),
            eta    = Var("eta", float, precision=12),
            phi    = Var("phi", float, precision=12),
            mass   = Var("mass", float, precision=10),
            charge = Var("charge", int),
            
            # Track Quality and Impact Parameters
            dz      = Var("dz", float, precision=10, doc="longitudinal impact parameter with respect to PV"),
            dxy     = Var("dxy", float, precision=10, doc="transverse impact parameter with respect to PV"),
            dzErr   = Var("dzError", float, precision=10),
            dxyErr  = Var("dxyError", float, precision=10),
            
            # Track Reconstruction Details
            lostInnerHits = Var("lostInnerHits", int, doc="number of lost inner hits"),
            numberOfPixelHits = Var("numberOfPixelHits", int, doc="number of valid pixel hits"),
            numberOfHits = Var("numberOfHits", int, doc="number of valid hits"),
            trackHighPurity = Var("trackHighPurity", bool, doc="track is marked as high purity"),
            
            # Isolation / Environment
            pdgId = Var("pdgId", int, doc="PDG identifier"),
        )
    )


    process.triggerTableTau3Mu = cms.EDProducer("myTriggerTableProducer",
        l1Src = cms.InputTag("gtStage2Digis"),
        hltSrc = cms.InputTag("TriggerResults", "", "HLT"),
        name = cms.string("Trigger"), # name of the table in the output
        doc = cms.string("L1 and HLT bits for Tau3Mu analysis"),
        extension = cms.bool(False),
        l1Seeds = L1_path_list,
        saveInitial = cms.bool(True),  # also save the L1 decisions before prescale (*_initial)
        hltPaths = HLT_path_list
    )

    # BPH Vertex Table
    process.pvTable = cms.EDProducer("PVertexBPHTable",
    pvSrc = cms.InputTag("offlineSlimmedPrimaryVertices"),
    goodPvCut = cms.string("!isFake && ndof > 4 && abs(z) <= 24 && position.Rho <= 2"), 
    pvName = cms.string("PVtx")
    )

    process.puTable = cms.EDProducer("NPUTablesProducer",
            src = cms.InputTag("slimmedAddPileupInfo"),
            pvsrc = cms.InputTag("offlineSlimmedPrimaryVertices"),
            zbins = cms.vdouble( [0.0,1.7,2.6,3.0,3.5,4.2,5.2,6.0,7.5,9.0,12.0] ),
            savePtHatMax = cms.bool(True),
    )

    # Per-path trigger matching (MuonTriggerSelector): dR and relative dPt to the matched object of each path
    for _path in HLT_path_list:
        setattr(process.TrgMatchMuonTable.variables, _path + "_dR",
                Var("userFloat('%s_dR')" % _path, float, doc="dR to the matched HLT object of " + _path + " (999 if not matched)"))
        setattr(process.TrgMatchMuonTable.variables, _path + "_dPt",
                Var("userFloat('%s_dPt')" % _path, float, doc="(pT_trg - pT_reco)/pT_trg for " + _path + " (999 if not matched)"))

    # BeamSpot table (position and widths) and, for MC, generator / parton-shower weights
    process.bsTable = beamSpotTable.clone()
    process.bsTable.variables.x = Var("position().x()", float, doc="BeamSpot center, x coordinate (cm)", precision=-1)
    process.bsTable.variables.y = Var("position().y()", float, doc="BeamSpot center, y coordinate (cm)", precision=-1)
    process.bsTable.variables.xError = Var("x0Error()", float, precision=-1)
    process.bsTable.variables.yError = Var("y0Error()", float, precision=-1)
    process.bsTable.variables.BeamWidthX = Var("BeamWidthX()", float, precision=-1)
    process.bsTable.variables.BeamWidthY = Var("BeamWidthY()", float, precision=-1)
    process.bsTable.variables.dxdz = Var("dxdz()", float, precision=-1)
    process.bsTable.variables.dydz = Var("dydz()", float, precision=-1)
    if isMC:
        process.myGenWeightsTable = genWeightsTable.clone()

    # Gen Particle Table: Stores MC truth information (Only if isMC)
    if isMC:
        process.myGenParticleTable = simpleGenParticleFlatTableProducer.clone(
            src = cms.InputTag("myFinalGenParticles"),
            name= cms.string("GenPart"),
            externalVariables = cms.PSet(
                iso = ExtVar(cms.InputTag("myGenIso"), float, precision=8, doc="Gen Isolation"),
            ),
            variables = cms.PSet(
                pt               = Var("pt",  float),
                phi              = Var("phi", float),
                eta              = Var("eta",  float),
                mass             = Var("mass",  float),
                pdgId            = Var("pdgId", int),
                status           = Var("status", int),
                genPartIdxMother = Var("?numberOfMothers>0?motherRef(0).key():-1", "int16"),
                vx               = Var("vx", float, doc="production vertex x (cm)"),
                vy               = Var("vy", float, doc="production vertex y (cm)"),
                vz               = Var("vz", float, doc="production vertex z (cm)"),
                statusFlags      = genParticleTable.variables.statusFlags,
            )
        )

    # --- 5. FINAL EXECUTION SEQUENCE ---

    # Filter Sequence
    process.tau3muSequence = cms.Sequence(
        process.hltFilter +
        process.selectedMuons +
        process.threeMuonsFilter +
        process.ThreeMuonsCand +
        process.ThreeMuonsCandFilter
    )

    # MC-specific modules
    if isMC:
        process.tau3muSequence += (
            process.myFinalGenParticles +
            process.myGenIso +
            process.muonGenMatch +
            process.muonsWithMatch
        )

    # Candidate construction and table filling
    process.tau3muSequence += (
        process.tau3muBuilder + 
        process.tau3muTable + 
        process.muonBPH +
        process.TrgMatchMuonTable +
        process.triggerTableTau3Mu +
        process.pvTable +
        process.puTable +
        process.trackTable
    )

    process.tau3muSequence += process.bsTable

    # Append Gen Table and generator weights if MC
    if isMC:
        process.tau3muSequence += process.myGenParticleTable
        process.tau3muSequence += process.myGenWeightsTable