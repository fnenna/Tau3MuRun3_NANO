import os
import sys
import awkward as ak
import dask
import dask_awkward as dak
import hist
import uproot
import vector

vector.register_awkward()

# Redirect standard error (stderr) to a file
sys.stderr = open('errors.txt', 'w')

# L1 seeds of HLT_DoubleMu3_TkMu_DsTau3Mu_v, HLT_DoubleMu3_Trk_Tau3mu_v and HLT_DoubleMu4_3_LowMass_v
# (2024 menu); they must match L1_path_list in Tau3muNANO/python/Tau3mu_builder_cff.py
L1_SEEDS = [
    "L1_DoubleMu0er1p4_SQ_OS_dR_Max1p4",
    "L1_DoubleMu4er2p0_SQ_OS_dR_Max1p6",
    "L1_DoubleMu4p5_SQ_OS_dR_Max1p2",
    "L1_DoubleMu0er1p5_SQ_OS_dR_Max1p4",
    "L1_DoubleMu4_SQ_OS_dR_Max1p2",
    "L1_DoubleMu3er2p0_SQ_OS_dR_Max1p6",
    "L1_DoubleMu0er2p0_SQ_OS_dEta_Max1p5",
    "L1_DoubleMu0er2p0_SQ_OS_dEta_Max1p6",
    "L1_DoubleMu0er1p4_SQ_OS_dEta_Max1p2",
    "L1_DoubleMu0er1p5_SQ_OS_dEta_Max1p2",
    "L1_DoubleMu0er1p4_OQ_OS_dEta_Max1p6",
    "L1_DoubleMu5_SQ_OS_dR_Max1p6",
    "L1_TripleMu_3SQ_2p5SQ_0_OS_Mass_Max12",
    "L1_TripleMu_4SQ_2p5SQ_0_OS_Mass_Max12",
    "L1_TripleMu_5SQ_3SQ_0_DoubleMu_5_3_SQ_OS_Mass_Max9",
    "L1_TripleMu_5SQ_3SQ_0OQ_DoubleMu_5_3_SQ_OS_Mass_Max9",
    "L1_TripleMu_2SQ_1p5SQ_0OQ_Mass_Max12",
    "L1_TripleMu_3SQ_2p5SQ_0OQ_Mass_Max12",
]
# Seeds at prescale 1 in every 2024 column (brilcalc, runs 380115-386924)
L1_UNPRESCALED_LOWMASS = [
    "L1_DoubleMu0er1p4_SQ_OS_dR_Max1p4",
    "L1_DoubleMu4er2p0_SQ_OS_dR_Max1p6",
    "L1_DoubleMu4p5_SQ_OS_dR_Max1p2",
]
# tau3mu paths (TkMu / Trk): in addition the two TripleMu seeds always at PS 1
L1_UNPRESCALED_TAU3MU = L1_UNPRESCALED_LOWMASS + [
    "L1_TripleMu_4SQ_2p5SQ_0_OS_Mass_Max12",
    "L1_TripleMu_5SQ_3SQ_0_DoubleMu_5_3_SQ_OS_Mass_Max9",
]

# Internal helper to keep the code readable
def dak_max3(a, b, c):
    return dak.where(a > b, 
                     dak.where(a > c, a, c), 
                     dak.where(b > c, b, c))

def DimuonMass(sub_df, first=1, second=2):
    # "lazy" quadrivectors
    mu1 = ak.zip({
        "pt": sub_df[f"Muon_pt_{first}"], 
        "eta": sub_df[f"Muon_eta_{first}"], 
        "phi": sub_df[f"Muon_phi_{first}"], 
        # Use the muon mass, NOT Muon_energy: in the NANO, energy is stored with precision=12
        # (~12-bit mantissa), which spoils the invariant mass of two close-by muons
        # (the phi peak was strongly smeared).
        "mass": sub_df[f"Muon_pt_{first}"] * 0 + 0.1056583755
    }, with_name="Momentum4D")

    mu2 = ak.zip({
        "pt": sub_df[f"Muon_pt_{second}"], 
        "eta": sub_df[f"Muon_eta_{second}"], 
        "phi": sub_df[f"Muon_phi_{second}"], 
        # Use the muon mass, NOT Muon_energy: in the NANO, energy is stored with precision=12
        # (~12-bit mantissa), which spoils the invariant mass of two close-by muons
        # (the phi peak was strongly smeared).
        "mass": sub_df[f"Muon_pt_{second}"] * 0 + 0.1056583755
    }, with_name="Momentum4D")

    # Sum of quadrivectors
    dimuon = mu1 + mu2
    invariant_mass = dimuon.mass
    
    # Apply the charge mask (OS = Opposite Sign)
    return dak.where(sub_df[f"DiMu{first}{second}_charge"] != 0, 0, invariant_mass)


def process_tau3mu_events(sub_df, isMC):
    # (HLT_adaptation preselection removed: it had an == / | precedence bug and was
    #  redundant with the HLT cut below, as in dsPhiPi_analyser.py)
    sub_df["isMC"] = isMC
    cutflow_lazy = {}
    # CUT 0 : Before cuts - skip event if no good triplets
    AnyTriplets = (sub_df.nTau3Mu >= 0)
    cutflow_lazy["BeforeCuts"] = dak.sum(AnyTriplets)
    # Save the number of events that have good triplets
    GoodTriplets = (sub_df.nTau3Mu >= 1)
    sub_df = sub_df[GoodTriplets]
    # CUT 1 : Check L1 and HLT decision
    # Check L1 trigger: no L1 cut (as in dsPhiPi_analyser.py), the individual bits are saved
    '''
    L1_triggers = ["Trigger_L1_DoubleMu0er1p5_SQ_OS_dR_Max1p4",
                   "Trigger_L1_DoubleMu0er1p4_SQ_OS_dR_Max1p4",
                   "Trigger_L1_DoubleMu4_SQ_OS_dR_Max1p2",
                   "Trigger_L1_DoubleMu4p5_SQ_OS_dR_Max1p2",
                   "Trigger_L1_TripleMu_5SQ_3SQ_0OQ_DoubleMu_5_3_SQ_OS_Mass_Max9",
                   "Trigger_L1_TripleMu_5SQ_3SQ_0_DoubleMu_5_3_SQ_OS_Mass_Max9",
                   "Trigger_L1_DoubleMu0er2p0_SQ_OS_dEta_Max1p6",
                   "Trigger_L1_DoubleMu0er2p0_SQ_OS_dEta_Max1p5",
                   "Trigger_L1_TripleMu_2SQ_1p5SQ_0OQ_Mass_Max12",
                   "Trigger_L1_TripleMu_3SQ_2p5SQ_0OQ_Mass_Max12",        
    ]
    L1_passed = (sub_df[L1_triggers[0]]==1)
    for i in range(1, len(L1_triggers)):
        L1_passed = L1_passed | (sub_df[L1_triggers[i]]==1)
    dak_L1mask = L1_passed
    dak_L1Tpassed = dak.sum(dak_L1mask) 
    cutflow_lazy["L1Tpassed"] = dak_L1Tpassed # Count the survivors
    '''
    # From now on I only take into account the events that have at least one of the required L1 passed.
    # cast to int64 BEFORE multiplying: some bits are uint8 and 1000 overflows (NumPy 2)
    _i64 = lambda b: dak.values_astype(sub_df[b], "int64")
    L1seed = (1*_i64("Trigger_L1_DoubleMu0er1p5_SQ_OS_dR_Max1p4")
            + 10*_i64("Trigger_L1_DoubleMu4_SQ_OS_dR_Max1p2")
            + 100*_i64("Trigger_L1_DoubleMu0er2p0_SQ_OS_dEta_Max1p6")
            + 1000*_i64("Trigger_L1_TripleMu_2SQ_1p5SQ_0OQ_Mass_Max12"))
    sub_df["L1seed"] = L1seed

    # Individual L1 bits (after prescale) and, if present, *_initial (before prescale).
    # Seeds missing in the input ntuple (old productions) are skipped.
    input_fields = set(dak.fields(sub_df))
    L1_bits_saved = [f"Trigger_{s}{suf}" for s in L1_SEEDS for suf in ("", "_initial")
                     if f"Trigger_{s}{suf}" in input_fields]
    # OR of the seeds never prescaled in 2024: L1_unprescaled (LowMass) and L1_unprescaled_tau3mu (tau3mu paths)
    for label, seeds in (("L1_unprescaled", L1_UNPRESCALED_LOWMASS), ("L1_unprescaled_tau3mu", L1_UNPRESCALED_TAU3MU)):
        for suf in ("", "_initial"):
            names = [f"Trigger_{s}{suf}" for s in seeds]
            if all(n in input_fields for n in names):
                unpresc = sub_df[names[0]] == 1
                for n in names[1:]:
                    unpresc = unpresc | (sub_df[n] == 1)
                sub_df[f"{label}{suf}"] = dak.values_astype(unpresc, "int64")
                L1_bits_saved.append(f"{label}{suf}")

    # Check HLT
    # Path common to signal and control channel (Ds->phi pi): HLT_DoubleMu4_3_LowMass
    HLT_passed = (sub_df["Trigger_HLT_DoubleMu4_3_LowMass_v"]==1)
    dak_HLTmask = HLT_passed
    dak_HLTpassed = dak.sum(dak_HLTmask)  
    cutflow_lazy["HLTpassed"] = dak_HLTpassed
    HLTpath = (1*_i64("Trigger_HLT_DoubleMu3_TkMu_DsTau3Mu_v")
            + 10*_i64("Trigger_HLT_DoubleMu4_3_LowMass_v")
            + 100*_i64("Trigger_HLT_DoubleMu4_LowMass_Displaced_v")
            + 1000*_i64("Trigger_HLT_DoubleMu3_Trk_Tau3mu"))
    sub_df["HLTpath"] = HLTpath
    sub_df = sub_df[dak_HLTmask]
    # --------------------------------------------------------------------------------
    # STEP 1: Associate each muon and track in the triplets with their corresponding objects in the Muon/Track branches
    # --------------------------------------------------------------------------------
    columns_old = dak.fields(sub_df)
    for mu_idx in range(3):
        for i in range(len(columns_old)):
            if "Muon" in columns_old[i] and columns_old[i]!="nMuon":
                sub_df[f"{columns_old[i]}_{mu_idx+1}"] = sub_df[f"{columns_old[i]}"][sub_df[f"Tau3Mu_mu{mu_idx+1}_idx"]]
    # --- Combined Quality Variables (CombinedQuality) ---
    scalar_fields = ['run', 'luminosityBlock', 'event', 'nMuon', 'nTrack', 'nTau3Mu', 'L1seed', 'HLTpath', 'isMC']
    scalar_fields += L1_bits_saved
    # Pileup: nPVtx in both data and MC (data/MC studies, PU dependence); in MC also the true PU
    # (Pileup_nTrueInt is the right variable for reweighting to the official data profile)
    scalar_fields += [b for b in ["nPVtx"] if b in input_fields]
    if isMC>0:
        scalar_fields += [b for b in ["Pileup_nPU", "Pileup_nTrueInt"] if b in input_fields]

    # Gen-level tau info (MC only): pT, eta and mother pdgId of the first tau in GenPart.
    # NB: the GenParticlePruner in the NANO keeps only 431 (Ds) and b hadrons among possible mothers:
    # for D+ -> tau or W -> tau the saved mother is the closest kept ancestor (or -1).
    if isMC>0 and "GenPart_pdgId" in input_fields:
        is_tau = abs(sub_df.GenPart_pdgId) == 15
        has_tau = dak.any(is_tau, axis=1)
        tau_i = dak.argmax(is_tau, axis=1, keepdims=True)
        mom_i = sub_df.GenPart_genPartIdxMother[tau_i]
        mom_pdg = sub_df.GenPart_pdgId[dak.where(mom_i < 0, 0, mom_i)]
        sub_df["gen_tau_pt"] = dak.where(has_tau, dak.fill_none(dak.firsts(sub_df.GenPart_pt[tau_i]), -99.), -99.)
        sub_df["gen_tau_eta"] = dak.where(has_tau, dak.fill_none(dak.firsts(sub_df.GenPart_eta[tau_i]), -99.), -99.)
        sub_df["gen_tau_motherPdgId"] = dak.where(
            has_tau & dak.fill_none(dak.firsts(mom_i >= 0), False),
            dak.fill_none(dak.firsts(mom_pdg), 0), 0)
        scalar_fields += ["gen_tau_pt", "gen_tau_eta", "gen_tau_motherPdgId"]

    sub_df["max_Muon_combinedQuality_updatedSta"] = dak_max3(
        sub_df.Muon_cQ_uS_1, sub_df.Muon_cQ_uS_2, sub_df.Muon_cQ_uS_3
    )

    sub_df["max_Muon_combinedQuality_trkKink"] = dak_max3(
        sub_df.Muon_cQ_tK_1, sub_df.Muon_cQ_tK_2, sub_df.Muon_cQ_tK_3
    )
    
    sub_df["max_Muon_combinedQuality_glbKink"] = dak_max3(
        sub_df.Muon_cQ_gK_1, sub_df.Muon_cQ_gK_2, sub_df.Muon_cQ_gK_3
    )

    sub_df["max_Muon_combinedQuality_trkRelChi2"] = dak_max3(
        sub_df.Muon_cQ_tRChi2_1, sub_df.Muon_cQ_tRChi2_2, sub_df.Muon_cQ_tRChi2_3
    )

    sub_df["max_Muon_combinedQuality_staRelChi2"] = dak_max3(
        sub_df.Muon_cQ_sRChi2_1, sub_df.Muon_cQ_sRChi2_2, sub_df.Muon_cQ_sRChi2_3
    )

    sub_df["max_Muon_combinedQuality_chi2LocalPosition"] = dak_max3(
        sub_df.Muon_cQ_Chi2LP_1, sub_df.Muon_cQ_Chi2LP_2, sub_df.Muon_cQ_Chi2LP_3
    )

    sub_df["max_Muon_combinedQuality_chi2LocalMomentum"] = dak_max3(
        sub_df.Muon_cQ_Chi2LM_1, sub_df.Muon_cQ_Chi2LM_2, sub_df.Muon_cQ_Chi2LM_3
    )

    sub_df["max_Muon_combinedQuality_localDistance"] = dak_max3(
        sub_df.Muon_cQ_lD_1, sub_df.Muon_cQ_lD_2, sub_df.Muon_cQ_lD_3
    )

    sub_df["max_Muon_combinedQuality_globalDeltaEtaPhi"] = dak_max3(
        sub_df.Muon_cQ_gDEP_1, sub_df.Muon_cQ_gDEP_2, sub_df.Muon_cQ_gDEP_3
    )

    sub_df["max_Muon_combinedQuality_tightMatch"] = dak_max3(
        sub_df.Muon_cQ_tM_1, sub_df.Muon_cQ_tM_2, sub_df.Muon_cQ_tM_3
    )

    sub_df["max_Muon_combinedQuality_glbTrackProbability"] = dak_max3(
        sub_df.Muon_cQ_gTP_1, sub_df.Muon_cQ_gTP_2, sub_df.Muon_cQ_gTP_3
    )

    # --- Compatibilità e MVA ---

    sub_df["max_Muon_caloCompatibility"] = dak_max3(
        sub_df.Muon_caloComp_1, sub_df.Muon_caloComp_2, sub_df.Muon_caloComp_3
    )

    sub_df["max_Muon_segmentCompatibility"] = dak_max3(
        sub_df.Muon_segmComp_1, sub_df.Muon_segmComp_2, sub_df.Muon_segmComp_3
    )

    sub_df["max_Muon_softMvaValue"] = dak_max3(
        sub_df.Muon_softMva_1, sub_df.Muon_softMva_2, sub_df.Muon_softMva_3
    )
    
    # Compute dimuon charge sum
    sub_df["DiMu12_charge"] = sub_df["Muon_charge_1"] + sub_df["Muon_charge_2"]
    sub_df["DiMu13_charge"] = sub_df["Muon_charge_1"] + sub_df["Muon_charge_3"]
    sub_df["DiMu23_charge"] = sub_df["Muon_charge_2"] + sub_df["Muon_charge_3"]
    # utility branches 
    # Dimuon masses: use the full-precision masses from the SV-refitted tracks computed in the
    # builder (Tau3Mu_refit_massIJ, newer NANO) when available; otherwise recompute them from the
    # NANO Muon table (pt, eta, phi + muon mass). Same-sign pairs are set to 0 in both cases.
    for i, j in ((1, 2), (1, 3), (2, 3)):
        refit_branch = f"Tau3Mu_refit_mass{i}{j}"
        if refit_branch in input_fields:
            sub_df[f"DiMu{i}{j}_Mass"] = dak.where(sub_df[f"DiMu{i}{j}_charge"] != 0, 0, sub_df[refit_branch])
        else:
            sub_df[f"DiMu{i}{j}_Mass"] = DimuonMass(sub_df, i, j)

    mask1 = (sub_df.DiMu12_Mass > 0) & (sub_df.DiMu23_Mass > 0)
    dimu_OS1_case1 = ak.where(sub_df.Tau3Mu_dr12 < sub_df.Tau3Mu_dr23, sub_df.DiMu12_Mass, sub_df.DiMu23_Mass)
    dimu_OS2_case1 = ak.where(sub_df.Tau3Mu_dr12 < sub_df.Tau3Mu_dr23, sub_df.DiMu23_Mass, sub_df.DiMu12_Mass)

    mask2 = (sub_df.DiMu12_Mass > 0) & (sub_df.DiMu13_Mass > 0)
    dimu_OS1_case2 = ak.where(sub_df.Tau3Mu_dr12 < sub_df.Tau3Mu_dr13, sub_df.DiMu12_Mass, sub_df.DiMu13_Mass)
    dimu_OS2_case2 = ak.where(sub_df.Tau3Mu_dr12 < sub_df.Tau3Mu_dr13, sub_df.DiMu13_Mass, sub_df.DiMu12_Mass)

    mask3 = (sub_df.DiMu13_Mass > 0) & (sub_df.DiMu23_Mass > 0)
    dimu_OS1_case3 = ak.where(sub_df.Tau3Mu_dr13 < sub_df.Tau3Mu_dr23, sub_df.DiMu13_Mass, sub_df.DiMu23_Mass)
    dimu_OS2_case3 = ak.where(sub_df.Tau3Mu_dr13 < sub_df.Tau3Mu_dr23, sub_df.DiMu23_Mass, sub_df.DiMu13_Mass)

    dimu_OS1 = ak.where(mask1, dimu_OS1_case1, 
                ak.where(mask2, dimu_OS1_case2, 
                    ak.where(mask3, dimu_OS1_case3, 0)))

    dimu_OS2 = ak.where(mask1, dimu_OS2_case1, 
                ak.where(mask2, dimu_OS2_case2, 
                    ak.where(mask3, dimu_OS2_case3, 0)))

    sub_df["DiMu_OS1"] = dimu_OS1
    sub_df["DiMu_OS2"] = dimu_OS2

    # phi(1020) / omega(782) -> mumu veto on the OS pairs of the triplet (AN-24-058, App. dimuon vetoes):
    # mass windows per triplet-eta category (A |eta|<0.9, B 0.9-1.8, C >=1.8).
    # NOT applied: the category and the flags are saved (1 = event to be vetoed).
    abs_eta = abs(sub_df.Tau3Mu_eta)
    category = dak.where(abs_eta < 0.9, 0, dak.where(abs_eta < 1.8, 1, 2))
    win_phi = dak.where(category == 0, 0.033, dak.where(category == 1, 0.042, 0.046))
    win_omega = dak.where(category == 0, 0.026, dak.where(category == 1, 0.029, 0.059))
    M_PHI, M_OMEGA = 1.019461, 0.78266

    def _in_window(m, m0, w):
        return (m > 0) & (abs(m - m0) < w)

    veto_phi = _in_window(dimu_OS1, M_PHI, win_phi) | _in_window(dimu_OS2, M_PHI, win_phi)
    veto_omega = _in_window(dimu_OS1, M_OMEGA, win_omega) | _in_window(dimu_OS2, M_OMEGA, win_omega)
    sub_df["category"] = dak.values_astype(category, "int32")
    sub_df["vetoPhi"] = dak.values_astype(veto_phi, "int32")
    sub_df["vetoOmega"] = dak.values_astype(veto_omega, "int32")
    sub_df["vetoPhiOmega"] = dak.values_astype(veto_phi | veto_omega, "int32")
    # --------------------------------------------------------------------------------
    # STEP 2: Physics Cuts
    # --------------------------------------------------------------------------------
    
    # Acceptance cuts (Endcap + Track)
    muon1_acceptance_barrel = ((abs(sub_df.Muon_eta_1) <= 1.2) & (sub_df.Muon_pt_1 > 3.5))
    muon2_acceptance_barrel = ((abs(sub_df.Muon_eta_2) <= 1.2) & (sub_df.Muon_pt_2 > 3.5))
    muon3_acceptance_barrel = ((abs(sub_df.Muon_eta_3) <= 1.2) & (sub_df.Muon_pt_3 > 3.5))
    muon1_acceptance_endcap = (((abs(sub_df.Muon_eta_1) > 1.2) & (abs(sub_df.Muon_eta_1) < 2.4)) & (sub_df.Muon_pt_1 > 2.0))
    muon2_acceptance_endcap = (((abs(sub_df.Muon_eta_2) > 1.2) & (abs(sub_df.Muon_eta_2) < 2.4)) & (sub_df.Muon_pt_2 > 2.0))
    muon3_acceptance_endcap = (((abs(sub_df.Muon_eta_3) > 1.2) & (abs(sub_df.Muon_eta_3) < 2.4)) & (sub_df.Muon_pt_3 > 2.0))

    muon_acceptance = (
        (muon1_acceptance_barrel | muon1_acceptance_endcap) &
        (muon2_acceptance_barrel | muon2_acceptance_endcap) &
        (muon3_acceptance_barrel | muon3_acceptance_endcap)
    )

    acceptance = muon_acceptance

    # Muon ID requirements
    muon_id = (
        (sub_df.Muon_isGlobal_1 == 1) &
        (sub_df.Muon_isGlobal_2 == 1) &
        (sub_df.Muon_isGlobal_3 == 1) &
        (sub_df.Muon_isMedium_1 == 1) &
        (sub_df.Muon_isMedium_2 == 1) &
        (sub_df.Muon_isMedium_3 == 1)
    )


    # Combine all base cuts
    base_cuts = acceptance & muon_id #& pv_sv_significance_cut
    dak_base_cuts = dak.sum(dak.any(base_cuts, axis=1)) 
    selected_fields = [
        col for col in dak.fields(sub_df)
        if ((col not in columns_old) or (
            ("Tau3Mu" in col) and (col != "nTau3Mu") and ("HLT" not in col)
        )) and (col not in scalar_fields)   # gen_tau_* are per event, not per candidate
    ]

    # dR < 0.8 as in AN-24-058 (was 0.6: it removed signal in a way that cannot be recovered offline);
    # dz < 2.5 stays looser than the AN (0.5 cm), which can be applied offline with Tau3Mu_dz12/13/23
    dR_good = (sub_df.Tau3Mu_dr12<0.8)&(sub_df.Tau3Mu_dr13<0.8)&(sub_df.Tau3Mu_dr23<0.8)
    dZ_good = (sub_df.Tau3Mu_dz12<2.5)&(sub_df.Tau3Mu_dz13<2.5)&(sub_df.Tau3Mu_dz23<2.5)
    # Vertex significance cut
    # BS-SV as dsPhiPi and the 2022-2023 analyzer. Loose (3.0): the nominal cut (3.5) is applied offline,
    # so that the efficiency of the 3.5 cut can be checked/corrected (MC vertex errors ~9% smaller than in data)
    pv_sv_significance_cut = (sub_df.Tau3Mu_flightDistBSSig >= 3.0)

    dr_dz_sign = (dR_good&dZ_good&pv_sv_significance_cut)
    tri_muon_mass_cut = ((sub_df.Tau3Mu_mass >= 1.62) & (sub_df.Tau3Mu_mass <= 2.))

    # Trigger matching to the HLT_DoubleMu4_3_LowMass objects (dimuon path): AT LEAST TWO of the
    # three muons are required (any pair). Requiring exactly mu1 and mu2 lost ~13% of the signal MC
    # (Ds->tau, 2024: 86.6% vs 99.4%), because the trigger can fire on (1,3) or (2,3).
    # trigMatchMask = bit0 mu1 + bit1 mu2 + bit2 mu3; trigMatch12 = old requirement (mu1 and mu2).
    # New ntuples store dR/dPt per path (Muon_<path>_dR/_dPt); the legacy Muon_trgDR/trgDPT refer to the
    # best-dR matched path (old ntuples: to the last matched path), so the per-path ones are used if present.
    _drb = "Muon_HLT_DoubleMu4_3_LowMass_v_dR" if "Muon_HLT_DoubleMu4_3_LowMass_v_dR" in input_fields else "Muon_trgDR"
    _dptb = "Muon_HLT_DoubleMu4_3_LowMass_v_dPt" if "Muon_HLT_DoubleMu4_3_LowMass_v_dPt" in input_fields else "Muon_trgDPT"
    def _trig_match(n):
        return ((sub_df[f"Muon_HLT_DoubleMu4_3_LowMass_v_{n}"] > 0)
                & (abs(sub_df[f"{_drb}_{n}"]) < 0.03) & (abs(sub_df[f"{_dptb}_{n}"]) < 0.1))
    tm1, tm2, tm3 = _trig_match(1), _trig_match(2), _trig_match(3)
    trig_match_pair = (tm1 & tm2) | (tm1 & tm3) | (tm2 & tm3)
    sub_df["trigMatchMask"] = (dak.values_astype(tm1, "int32") + 2*dak.values_astype(tm2, "int32")
                               + 4*dak.values_astype(tm3, "int32"))
    sub_df["trigMatch12"] = dak.values_astype(tm1 & tm2, "int32")
    selected_fields += ["trigMatchMask", "trigMatch12"]

    cutflow_lazy["BaseCut"] = dak_base_cuts
    dak_dR_dZ_sign = dak.sum(dak.any(base_cuts&dr_dz_sign, axis=1))
    cutflow_lazy["dRdZ_significance"] = dak_dR_dZ_sign
    dak_tri_mass = dak.sum(dak.any(base_cuts&dr_dz_sign&tri_muon_mass_cut, axis=1))
    cutflow_lazy["TriMuonMassCut"] = dak_tri_mass
    cutflow_lazy["TriggerMatch12"] = dak.sum(dak.any(base_cuts&dr_dz_sign&tri_muon_mass_cut&tm1&tm2, axis=1))
    cutflow_lazy["TriggerMatchAnyPair"] = dak.sum(dak.any(base_cuts&dr_dz_sign&tri_muon_mass_cut&trig_match_pair, axis=1))

    for col in selected_fields:
        sub_df[col] = sub_df[col][base_cuts&dr_dz_sign&tri_muon_mass_cut&trig_match_pair]

    sub_df = sub_df[dak.num(sub_df.Tau3Mu_mass, axis=1) > 0]
    # number of triplets passing the selection (before choosing the best-chi2 one)
    sub_df["nTau3MuSel"] = dak.num(sub_df.Tau3Mu_mass, axis=1)
    scalar_fields += ["nTau3MuSel"]
    sorted_idx = dak.argsort(sub_df["Tau3Mu_chi2"])
    # I select only one triplet, the lowest chi2 one
    for col in selected_fields:
        sub_df[col] = sub_df[col][sorted_idx][:, 0]
    
    sub_df = sub_df[selected_fields+scalar_fields]

    return sub_df, cutflow_lazy

def Analysis_Tau3Mu(tree, dataset_name, output_path, era, isMC):
    # Detect whether input is data or MC
    if not isMC:
        isMC = 0
    else:
        # sample type from the output name or the MC era (MC_Ds_pre, MC_Bu_pre, MC_Bd_pre)
        tag = f"{dataset_name}_{era}"
        if "Ds" in tag:
            isMC=1
        elif "Bp" in tag or "Bu" in tag:
            isMC=2
        elif "B0" in tag or "Bd" in tag:
            isMC=3
        elif "Run4" in dataset_name:
            isMC=4
        else:
            isMC = 5  # Could be a flag used downstream in processing logic

    # 1. Main logic execution
    arrays, selection_cutflow_dict = process_tau3mu_events(tree, isMC=isMC)

    # 2. Preparation of write jobs
    jobs = []
    for i in range(arrays.npartitions):
        # Add .root for safety
        destination = os.path.join(output_path, f"ntuple_{i}")
        job = uproot.dask_write(arrays.partitions[i], destination=destination, compute=False)
        jobs.append(job)
    
    # 3. Extraction of keys and lazy values
    cutflow_labels = list(selection_cutflow_dict.keys())
    cut_values_lazy = [selection_cutflow_dict[label] for label in cutflow_labels]

    # 4. SINGLE COMPUTE (Writing + Counts)
    from dask.distributed import performance_report

    # ... inside the main function, where you do the compute ...
    with performance_report(filename=f"dask-report-{era}.html"):
        all_results = dask.compute(*jobs, *cut_values_lazy)
    
    # 5. Recovery of calculated counts
    # We take only the last N elements, where N is the number of cuts
    computed_cutflow = all_results[-len(cutflow_labels):]

    # --- SAVING ---
    
    # Initialize the histogram with the real labels extracted from the dictionary
    h = hist.Hist(
        hist.axis.StrCategory(cutflow_labels, name="cut"),
        storage=hist.storage.Double()
    )

    # Filling (ensure they are float/int and not dask objects)
    h[:] = [float(x) for x in computed_cutflow]

    # Saving with Uproot
    cutflow_path = os.path.join(output_path, "cutflow.root")
    with uproot.recreate(cutflow_path) as f:
        f["cutflow"] = h