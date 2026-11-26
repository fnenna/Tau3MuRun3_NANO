#include "FWCore/Framework/interface/global/EDProducer.h"
#include "FWCore/Framework/interface/Event.h"
#include "FWCore/ParameterSet/interface/ParameterSet.h"
#include "FWCore/Framework/interface/MakerMacros.h"
#include "DataFormats/PatCandidates/interface/Muon.h"
#include "DataFormats/PatCandidates/interface/CompositeCandidate.h"
#include "DataFormats/PatCandidates/interface/PackedCandidate.h"
#include "DataFormats/BeamSpot/interface/BeamSpot.h"
#include "TrackingTools/TransientTrack/interface/TransientTrackBuilder.h"
#include "TrackingTools/Records/interface/TransientTrackRecord.h"
#include "RecoVertex/KalmanVertexFit/interface/KalmanVertexFitter.h"
#include "PhysicsTools/Tau3muNANO/interface/PVRefitter.h"
#include "RecoVertex/VertexTools/interface/VertexDistance3D.h"
#include "RecoVertex/VertexTools/interface/VertexDistanceXY.h"
#include "TrackingTools/IPTools/interface/IPTools.h"
#include "DataFormats/MuonReco/interface/MuonSelectors.h"
#include "TVector3.h"
#include "TMath.h"
#include "candIsolation.h"

#include "DataFormats/MuonReco/interface/MuonChamberMatch.h"
#include "DataFormats/MuonReco/interface/MuonSegmentMatch.h"

namespace {
    typedef std::pair<const reco::MuonChamberMatch*, const reco::MuonSegmentMatch*> MatchPair;

    MatchPair getBetterMatch(const MatchPair& match1, const MatchPair& match2) {
        if (match2.first->detector() == MuonSubdetId::DT and
            match1.first->detector() != MuonSubdetId::DT)
            return match2;

        if (std::abs(match1.first->x - match1.second->x) >
            std::abs(match2.first->x - match2.second->x) )
            return match2;
            
        return match1;
    }
}

class Ds2Mu1TrkBuilder : public edm::global::EDProducer<> {
public:
    explicit Ds2Mu1TrkBuilder(const edm::ParameterSet& cfg) :
        muonsToken_(consumes<pat::MuonCollection>(cfg.getParameter<edm::InputTag>("muons"))),
        tracksToken_(consumes<pat::PackedCandidateCollection>(cfg.getParameter<edm::InputTag>("tracks"))),
        vtxToken_(consumes<reco::VertexCollection>(cfg.getParameter<edm::InputTag>("vertices"))),
        pcToken_(consumes<pat::PackedCandidateCollection>(cfg.getParameter<edm::InputTag>("candidates"))),
        bsToken_(consumes<reco::BeamSpot>(cfg.getParameter<edm::InputTag>("beamSpot"))),
        ttbToken_(esConsumes<TransientTrackBuilder, TransientTrackRecord>(edm::ESInputTag("", "TransientTrackBuilder"))) {
        produces<pat::CompositeCandidateCollection>();
    }

    void produce(edm::StreamID, edm::Event& evt, const edm::EventSetup& iSetup) const override {
        edm::Handle<pat::MuonCollection> muons;
        evt.getByToken(muonsToken_, muons);
        edm::Handle<pat::PackedCandidateCollection> tracks;
        evt.getByToken(tracksToken_, tracks);
        edm::Handle<reco::VertexCollection> vertices;
        evt.getByToken(vtxToken_, vertices);
        edm::Handle<pat::PackedCandidateCollection> candidates;
        evt.getByToken(pcToken_, candidates);
        edm::Handle<reco::BeamSpot> beamSpot;
        evt.getByToken(bsToken_, beamSpot);

        const auto& ttb = iSetup.getData(ttbToken_);
        auto ret_val = std::make_unique<pat::CompositeCandidateCollection>();
        PVRefitter pvRefitter;

        for (size_t i = 0; i < muons->size(); ++i) {
            for (size_t j = i + 1; j < muons->size(); ++j) {
                for (size_t k = 0; k < tracks->size(); ++k) {
                    
                    pat::CompositeCandidate cand;
                    const pat::Muon &m1 = muons->at(i), &m2 = muons->at(j);
                    const pat::PackedCandidate &tr = tracks->at(k);
                    auto dimu_p4 = m1.p4() + m2.p4();
                    double dR_13 = reco::deltaR(m1, tr);
                    double dR_23 = reco::deltaR(m2, tr);
                    double dR_12 = reco::deltaR(m1, m2);
                    if(dR_13 < 0.01 || dR_23 < 0.01 || dR_12 < 0.01) { continue; }

                    if (std::abs(m1.eta() - tr.eta()) < 1e-6 ||
                        std::abs(m2.eta() - tr.eta()) < 1e-6 ||
                        std::abs(m1.eta() - m2.eta()) < 1e-6) continue;
                    // 5. Triplet Raw Mass
                    auto p4_raw = dimu_p4 + tr.p4();
                    if (p4_raw.mass() <= 0.8 || p4_raw.mass() >= 3.0) continue;

                    if (m1.innerTrack().isNull() || m2.innerTrack().isNull() || !tr.hasTrackDetails()) continue;
                    if (std::abs(m1.charge() + m2.charge()) != 0) continue;
                    if (std::abs(m1.charge() + m2.charge() + tr.charge()) != 1) continue;
                    auto tt3 = ttb.build(tr.pseudoTrack());
                    if (!tt3.isValid()) { continue; }
                    // Building TTracks
                    std::vector<reco::TransientTrack> muTTracks = {
                        ttb.build(m1.innerTrack()), 
                        ttb.build(m2.innerTrack()), 
                        ttb.build(tr.pseudoTrack())
                    };

                    KalmanVertexFitter svFitter(true);
                    TransientVertex sv = svFitter.vertex(muTTracks);

                    if (!sv.isValid() || !sv.hasRefittedTracks()) {
                        continue;
                    }

                    // --- Refitted Kinematics ---
                    reco::Candidate::LorentzVector p4_ref(0,0,0,0);
                    std::vector<double> refit_pts;
                    int idx_rt = 0;
                    for(const auto& rt : sv.refittedTracks()) {
                        double mass_sq = (idx_rt < 2) ? 0.0111636 : 0.019479; // Muon mass vs Pion mass
                        p4_ref += reco::Candidate::LorentzVector(rt.track().px(), rt.track().py(), rt.track().pz(), std::sqrt(rt.track().p2() + mass_sq));
                        refit_pts.push_back(rt.track().pt());
                        idx_rt++;
                    }

                    // --- Per-leg refitted four-momenta (full precision) ---
                    // The refitted track is looked up from the original one, so the result does not
                    // depend on the ordering of sv.refittedTracks(). If a refitted track is missing,
                    // the original track is used and refit_ok is set to 0.
                    const double kMuonMass = 0.1056583755, kPionMass = 0.13957039;
                    std::vector<reco::Candidate::LorentzVector> refP4;
                    int refit_ok = 1;
                    for (size_t t = 0; t < muTTracks.size(); ++t) {
                        reco::TransientTrack rtt = sv.refittedTrack(muTTracks[t]);
                        if (!rtt.isValid()) refit_ok = 0;
                        const reco::Track& trk = rtt.isValid() ? rtt.track() : muTTracks[t].track();
                        const double m = (t < 2) ? kMuonMass : kPionMass;
                        refP4.emplace_back(trk.px(), trk.py(), trk.pz(), std::sqrt(trk.p2() + m * m));
                    }

                    // --- PV Selection ---
                    std::vector<int> validVtxIndices;
                    for (const auto& pfc : *candidates) {
                        if (pfc.charge() == 0 || pfc.vertexRef().isNull() || !pfc.hasTrackDetails()) continue;
                        int fromPV = pfc.fromPV(pfc.vertexRef().key());
                        if (fromPV < 2) continue;
                        if (fromPV == 2 && pfc.pvAssociationQuality() != pat::PackedCandidate::UsedInFitLoose) continue;
                        validVtxIndices.push_back(pfc.vertexRef().key());
                    }
                    std::sort(validVtxIndices.begin(), validVtxIndices.end());
                    validVtxIndices.erase(std::unique(validVtxIndices.begin(), validVtxIndices.end()), validVtxIndices.end());

                    uint b_idx = -1; double maxCos = -1.0;
                    TVector3 svP(sv.position().x(), sv.position().y(), sv.position().z());
                    TVector3 pT(p4_ref.px(), p4_ref.py(), p4_ref.pz());

                    for (size_t v = 0; v < vertices->size(); ++v) {
                        if (std::find(validVtxIndices.begin(), validVtxIndices.end(), (int)v) == validVtxIndices.end()) continue;
                        TVector3 dv(svP.x() - vertices->at(v).x(), svP.y() - vertices->at(v).y(), svP.z() - vertices->at(v).z());
                        double c = dv.Dot(pT) / (dv.Mag() * pT.Mag());
                        if (c > maxCos) { maxCos = c; b_idx = v; }
                    }

                    if (b_idx == (uint)-1) continue; 
                    const reco::Vertex& bestPV = vertices->at(b_idx);

                    std::vector<reco::TransientTrack> pvTTracks;
                    for (const auto& c : *candidates) {
                        if (c.charge() == 0 || !c.hasTrackDetails() || c.vertexRef().isNull() || c.vertexRef().key() != b_idx) continue;
                        int fromPV = c.fromPV(c.vertexRef().key());
                        if (fromPV < 2) continue;
                        if (fromPV == 2 && c.pvAssociationQuality() != pat::PackedCandidate::UsedInFitLoose) continue;
                        pvTTracks.push_back(ttb.build(c.pseudoTrack()));
                    }

                    auto [cleanPV, pvStatus] = pvRefitter.refit(muTTracks, bestPV, pvTTracks);
                    if (!(cleanPV.isValid() && pvStatus == 1)) continue;

                    // --- Displacement & Geometry ---
                    VertexDistanceXY distXY; VertexDistance3D dist3D;
                    auto d2d = distXY.distance(sv, cleanPV);
                    auto d3d = dist3D.distance(sv, cleanPV);
                    
                    reco::Vertex::Point bsP(beamSpot->x0(), beamSpot->y0(), beamSpot->z0());
                    reco::Vertex bsVertex(bsP, beamSpot->covariance3D());
                    auto dBS = distXY.distance(sv, bsVertex);

                    // Pointing Angle
                    GlobalVector flightDir(sv.position().x() - cleanPV.x(), sv.position().y() - cleanPV.y(), sv.position().z() - cleanPV.z());
                    GlobalVector momentum(p4_ref.px(), p4_ref.py(), p4_ref.pz());
                    double cosPointingAngle = 0;
                    if (flightDir.mag2() > 0 && momentum.mag2() > 0) {
                        cosPointingAngle = flightDir.unit().dot(momentum.unit());
                    }

                    cosPointingAngle = std::max(-1.0, std::min(1.0, cosPointingAngle));
                    double pointingAngle = std::acos(cosPointingAngle);
                    // remove contribution of the pion track from the muon PFisolation parameter:
                    float trk_pt = tr.pt();
                    float dr_m1_tr = reco::deltaR(m1, tr);
                    float dr_m2_tr = reco::deltaR(m2, tr);

                    auto get_cleaned_rel_iso = [&](const pat::Muon& mu, float dr_mu_tr, float R) {
                        auto iso = (R == 0.4) ? mu.pfIsolationR04() : mu.pfIsolationR03();
                        float sumCharged = iso.sumChargedHadronPt;
                        
                        // If the pion track is inside the cone, subtract it
                        if (dr_mu_tr < R) sumCharged -= trk_pt;
                        
                        float full_iso = std::max(0.f, sumCharged) + 
                                        std::max(0.f, iso.sumNeutralHadronEt + iso.sumPhotonEt - 0.5f * iso.sumPUPt);
                        return full_iso / mu.pt();
                    };

                    float mu1_iso03_clean = get_cleaned_rel_iso(m1, dr_m1_tr, 0.3);
                    float mu1_iso04_clean = get_cleaned_rel_iso(m1, dr_m1_tr, 0.4);
                    float mu2_iso03_clean = get_cleaned_rel_iso(m2, dr_m2_tr, 0.3);
                    float mu2_iso04_clean = get_cleaned_rel_iso(m2, dr_m2_tr, 0.4);

                    // --- Fill Candidate ---
                    cand.setP4(p4_ref);
                    cand.setCharge(m1.charge() + m2.charge() + tr.charge());
                    cand.setVertex(reco::Candidate::Point(sv.position().x(), sv.position().y(), sv.position().z()));

                    cand.addUserInt("mu1_idx", i); cand.addUserInt("mu2_idx", j); cand.addUserInt("tr_idx", k);
                    cand.addUserFloat("mu1_pt",  m1.pt());
                    cand.addUserFloat("mu1_eta", m1.eta());
                    cand.addUserFloat("mu1_phi", m1.phi());
                    cand.addUserFloat("mu1_charge", m1.charge());

                    cand.addUserFloat("mu2_pt",  m2.pt());
                    cand.addUserFloat("mu2_eta", m2.eta());
                    cand.addUserFloat("mu2_phi", m2.phi());
                    cand.addUserFloat("mu2_charge", m2.charge()); 
                    
                    cand.addUserFloat("tr_pt",  tr.pt());
                    cand.addUserFloat("tr_eta", tr.eta());
                    cand.addUserFloat("tr_phi", tr.phi());
                    cand.addUserFloat("tr_charge", tr.charge());

                    cand.addUserFloat("sv_mass", p4_ref.M());
                    cand.addUserFloat("sv_prob", TMath::Prob(sv.totalChiSquared(), sv.degreesOfFreedom()));
                    cand.addUserFloat("sv_chi2", sv.totalChiSquared());
                    cand.addUserFloat("sv_ndof", sv.degreesOfFreedom());
                    
                    cand.addUserFloat("sv_x", sv.position().x());
                    cand.addUserFloat("sv_y", sv.position().y());
                    cand.addUserFloat("sv_z", sv.position().z());
                    // Refit & PV
                    cand.addUserFloat("refit_mu1_pt", refit_pts[0]);
                    cand.addUserFloat("refit_mu2_pt", refit_pts[1]);
                    cand.addUserFloat("refit_tr_pt",  refit_pts[2]);
                    // Refitted directions and the phi -> mumu mass from the refitted tracks, computed
                    // here at full precision (the NANO Muon table stores pt/eta/phi/energy with precision=12)
                    cand.addUserInt("refit_ok", refit_ok);
                    cand.addUserFloat("refit_mu1_eta", refP4[0].eta());
                    cand.addUserFloat("refit_mu1_phi", refP4[0].phi());
                    cand.addUserFloat("refit_mu2_eta", refP4[1].eta());
                    cand.addUserFloat("refit_mu2_phi", refP4[1].phi());
                    cand.addUserFloat("refit_tr_eta", refP4[2].eta());
                    cand.addUserFloat("refit_tr_phi", refP4[2].phi());
                    cand.addUserFloat("refit_diMu_mass", (refP4[0] + refP4[1]).M());
                    cand.addUserFloat("pv_x", cleanPV.x());
                    cand.addUserFloat("pv_y", cleanPV.y());
                    cand.addUserFloat("pv_z", cleanPV.z());
                    cand.addUserFloat("pv_orig_x", bestPV.x()); 
                    cand.addUserFloat("pv_orig_y", bestPV.y()); 
                    cand.addUserFloat("pv_orig_z", bestPV.z());
                    // Displacement
                    cand.addUserFloat("flightDist", d3d.value());
                    cand.addUserFloat("flightDistErr", d3d.error());
                    cand.addUserFloat("flightDistSig", d3d.value() / d3d.error());
                    cand.addUserFloat("flightDistXY", d2d.value());
                    cand.addUserFloat("flightDistXYErr", d2d.error());
                    cand.addUserFloat("flightDistXYSig", d2d.value() / d2d.error());
                    cand.addUserFloat("flightDistBS", dBS.value());
                    cand.addUserFloat("flightDistBSErr", dBS.error());
                    cand.addUserFloat("flightDistBSSig", dBS.value() / dBS.error());
                    // Impact Parameters
                    cand.addUserFloat("dxy_mu1", m1.innerTrack()->dxy(cleanPV.position()));
                    cand.addUserFloat("dxy_mu2", m2.innerTrack()->dxy(cleanPV.position()));
                    cand.addUserFloat("dxy_tr",  tr.pseudoTrack().dxy(cleanPV.position()));
                    // High Purity & Isolation
                    cand.addUserInt("mu1_innerTrk_hp", m1.innerTrack()->quality(reco::TrackBase::highPurity));
                    cand.addUserInt("mu2_innerTrk_hp", m2.innerTrack()->quality(reco::TrackBase::highPurity));
                    cand.addUserInt("tr_innerTrk_hp",  tr.trackHighPurity());
                    // Candidate / per-leg track isolation and SV-PV covariances (shared with Tau3MuBuilder)
                    tau3mu_iso::fillIsolation(cand, p4_ref,
                        {{"mu1", m1.eta(), m1.phi(), m1.pt()}, {"mu2", m2.eta(), m2.phi(), m2.pt()}, {"tr", tr.eta(), tr.phi(), tr.pt()}},
                        *candidates, ttb, sv, cleanPV);
                    tau3mu_iso::fillVertexCovariance(cand, sv, cleanPV);
                    cand.addUserFloat("cosPointingAngle", cosPointingAngle);
                    cand.addUserFloat("pointingAngle", pointingAngle);

                    fillMatchInfo(m1, cand, "mu1");
                    fillMatchInfo(m2, cand, "mu2");

                    cand.addUserFloat("mu1_iso03_clean", mu1_iso03_clean);
                    cand.addUserFloat("mu1_iso04_clean", mu1_iso04_clean);
                    cand.addUserFloat("mu2_iso03_clean", mu2_iso03_clean);
                    cand.addUserFloat("mu2_iso04_clean", mu2_iso04_clean);

                    cand.addUserFloat("sigma_m", resoTriplMass(
                        m1.pt(), m1.eta(), m1.phi(),
                        m2.pt(), m2.eta(), m2.phi(),
                        tr.pt(), tr.eta(), tr.phi(),
                        m1.bestTrack()->ptError(),
                        m2.bestTrack()->ptError(),
                        tr.pseudoTrack().ptError()
                    ));
                    ret_val->push_back(cand);
                }
            }
        }
        evt.put(std::move(ret_val));
    }

    void fillMatchInfo(const pat::Muon& muon, pat::CompositeCandidate& cand, std::string prefix) const {
        const int n_stations = 2;
        std::vector<MatchPair> matches(n_stations, {nullptr, nullptr});
        for (const auto& cm : muon.matches()) {
            int s = cm.station() - 1;
            if (s < 0 || s >= n_stations) continue;
            for (const auto& sm : cm.segmentMatches) {
                if (!(sm.isMask(reco::MuonSegmentMatch::BestInStationByDR) && sm.isMask(reco::MuonSegmentMatch::BelongsToTrackByDR))) continue;
                MatchPair curr(&cm, &sm);
                matches[s] = (matches[s].first) ? getBetterMatch(matches[s], curr) : curr;
            }
        }
        for (int s = 0; s < n_stations; ++s) {
            std::string lbl = prefix + "_match" + std::to_string(s + 1);
            if (matches[s].first && matches[s].second) {
                float dX = matches[s].first->x - matches[s].second->x;
                float errX = std::sqrt(std::pow(matches[s].first->xErr, 2) + std::pow(matches[s].second->xErr, 2));
                cand.addUserFloat(lbl + "_dX", dX);
                cand.addUserFloat(lbl + "_pullX", (errX > 0) ? dX / errX : -999.f);
            } else {
                cand.addUserFloat(lbl + "_dX", -999.f); cand.addUserFloat(lbl + "_pullX", -999.f);
            }
        }
    }
    static float resoTriplMass(double pt1, double eta1, double phi1,
                            double pt2, double eta2, double phi2,
                            double pt3, double eta3, double phi3,
                            double dpt1, double dpt2, double dpt3,
                            double m1 = 0.10566,
                            double m2 = 0.10566,
                            double m3 = 0.13957)
    {
        auto Efun = [](double pt, double eta, double m) {
            return std::sqrt(pt*pt * std::cosh(eta)*std::cosh(eta) + m*m);
        };
        double E1 = Efun(pt1,eta1,m1), E2 = Efun(pt2,eta2,m2), E3 = Efun(pt3,eta3,m3);
        double Et  = E1 + E2 + E3;
        double Pxt = pt1*std::cos(phi1) + pt2*std::cos(phi2) + pt3*std::cos(phi3);
        double Pyt = pt1*std::sin(phi1) + pt2*std::sin(phi2) + pt3*std::sin(phi3);
        double Pzt = pt1*std::sinh(eta1) + pt2*std::sinh(eta2) + pt3*std::sinh(eta3);
        double M   = std::sqrt(std::max(0., Et*Et - Pxt*Pxt - Pyt*Pyt - Pzt*Pzt));
        if (M <= 0.) return 0.f;

        auto dMdpT = [&](double pt, double eta, double phi, double Ei) {
            return (Et*(pt*std::cosh(eta)*std::cosh(eta)/Ei)
                    - Pxt*std::cos(phi) - Pyt*std::sin(phi) - Pzt*std::sinh(eta)) / M;
        };
        double d1 = dMdpT(pt1,eta1,phi1,E1);
        double d2 = dMdpT(pt2,eta2,phi2,E2);
        double d3 = dMdpT(pt3,eta3,phi3,E3);
        return static_cast<float>(std::sqrt(d1*d1*dpt1*dpt1 + d2*d2*dpt2*dpt2 + d3*d3*dpt3*dpt3));
    }

private:
    const edm::EDGetTokenT<pat::MuonCollection> muonsToken_;
    const edm::EDGetTokenT<pat::PackedCandidateCollection> tracksToken_;
    const edm::EDGetTokenT<reco::VertexCollection> vtxToken_;
    const edm::EDGetTokenT<pat::PackedCandidateCollection> pcToken_;
    const edm::EDGetTokenT<reco::BeamSpot> bsToken_;
    const edm::ESGetToken<TransientTrackBuilder, TransientTrackRecord> ttbToken_;
};

DEFINE_FWK_MODULE(Ds2Mu1TrkBuilder);