/////////////////////////////// MuonTriggerSelector //////////////////////////
/// original authors: G Karathanasis (CERN),  G Melachroinos (NKUA)
// filters muons and produces 3 collections: all muons that pass the selection
// triggering muons and transient tracks of triggering muons

#include "FWCore/Framework/interface/Frameworkfwd.h"
#include "FWCore/Framework/interface/Event.h"
#include "FWCore/Framework/interface/MakerMacros.h"
#include "FWCore/Framework/interface/EventSetup.h"
#include "FWCore/Framework/interface/ESHandle.h"
#include "FWCore/Framework/interface/stream/EDProducer.h"
#include "FWCore/ParameterSet/interface/ParameterSet.h"
#include "FWCore/Utilities/interface/StreamID.h"
#include "FWCore/Common/interface/TriggerNames.h"

#include "DataFormats/Common/interface/TriggerResults.h"
#include "DataFormats/PatCandidates/interface/Muon.h"
#include "DataFormats/PatCandidates/interface/TriggerObjectStandAlone.h"
#include "DataFormats/PatCandidates/interface/PackedTriggerPrescales.h"
#include "DataFormats/PatCandidates/interface/TriggerPath.h"
#include "DataFormats/PatCandidates/interface/TriggerEvent.h"
#include "DataFormats/PatCandidates/interface/TriggerAlgorithm.h"

#include "MagneticField/Engine/interface/MagneticField.h"
#include "MagneticField/Records/interface/IdealMagneticFieldRecord.h"

#include "CommonTools/Utils/interface/StringCutObjectSelector.h"
#include "helper.h"
#include "DataFormats/Math/interface/deltaR.h"
#include <algorithm>

using namespace std;

constexpr bool debug = false;

class MuonTriggerSelector : public edm::stream::EDProducer<> {
public:
  explicit MuonTriggerSelector(const edm::ParameterSet &iConfig);
  ~MuonTriggerSelector() override {};

private:
  void produce(edm::Event &, const edm::EventSetup &) override;
  const edm::ESGetToken<MagneticField, IdealMagneticFieldRecord> bFieldToken_;
  edm::EDGetTokenT<std::vector<pat::Muon>> muonSrc_;
  edm::EDGetTokenT<edm::TriggerResults> triggerBits_;
  edm::EDGetTokenT<std::vector<pat::TriggerObjectStandAlone>> triggerObjects_;
  edm::EDGetTokenT<pat::PackedTriggerPrescales> triggerPrescales_;
  const StringCutObjectSelector<pat::Muon> muon_selection_;
  // for trigger match
  const double maxdR_;
  // triggers
  std::vector<std::string> HLTPaths_;
};

MuonTriggerSelector::MuonTriggerSelector(const edm::ParameterSet &iConfig)
    : bFieldToken_(esConsumes<MagneticField, IdealMagneticFieldRecord>()),
      muonSrc_(consumes<std::vector<pat::Muon>>(iConfig.getParameter<edm::InputTag>("muonCollection"))),
      triggerBits_(consumes<edm::TriggerResults>(iConfig.getParameter<edm::InputTag>("bits"))),
      triggerObjects_(
          consumes<std::vector<pat::TriggerObjectStandAlone>>(iConfig.getParameter<edm::InputTag>("objects"))),
      triggerPrescales_(consumes<pat::PackedTriggerPrescales>(iConfig.getParameter<edm::InputTag>("prescales"))),
      muon_selection_{iConfig.getParameter<std::string>("muonSelection")},
      maxdR_(iConfig.getParameter<double>("maxdR_matching")),
      HLTPaths_(iConfig.getParameter<std::vector<std::string>>("HLTPaths"))  // multiple paths with comma
{
  // outputs
  produces<pat::MuonCollection>("AllMuons");
  produces<pat::MuonCollection>("SelectedMuons");
  produces<TransientTrackCollection>("SelectedTransientMuons");
}

void MuonTriggerSelector::produce(edm::Event &iEvent, const edm::EventSetup &iSetup) {
  // Trigger matching, path by path:
  //  - the HLT objects of a path are those that passed its last filter (hasPathName(pattern, true, true)),
  //    taken from slimmedPatTrigger after unpacking the path names;
  //  - each reco muon is matched to the closest object of that path with dR < maxdR_ (dR computed with
  //    reco::deltaR, i.e. with the phi difference wrapped into [-pi, pi]);
  //  - the matching is one-to-one: (muon, object) pairs are assigned in increasing dR, so that two muons
  //    can not be matched to the same object;
  //  - a path name without the version suffix is matched as <name>_v*, so that e.g.
  //    HLT_DoubleMu3_Trk_Tau3mu does not also match HLT_DoubleMu3_Trk_Tau3mu_NoL1Mass_v*.
  // Output per muon and per path: <path> (1 if matched), <path>_dR, <path>_dPt = (pT_trg - pT_reco)/pT_trg.
  // Legacy outputs: isTriggering (matched to any path), trgDR / trgDPT (of the best-dR matched path).
  const auto &bField = iSetup.getData(bFieldToken_);

  edm::Handle<edm::TriggerResults> triggerBits;
  iEvent.getByToken(triggerBits_, triggerBits);
  edm::Handle<std::vector<pat::TriggerObjectStandAlone>> triggerObjects;
  iEvent.getByToken(triggerObjects_, triggerObjects);
  edm::Handle<std::vector<pat::Muon>> muons;
  iEvent.getByToken(muonSrc_, muons);

  std::unique_ptr<pat::MuonCollection> allmuons_out(new pat::MuonCollection);
  std::unique_ptr<pat::MuonCollection> muons_out(new pat::MuonCollection);
  std::unique_ptr<TransientTrackCollection> trans_muons_out(new TransientTrackCollection);

  const size_t nPaths = HLTPaths_.size();
  const size_t nMuons = muons->size();

  // Path patterns: "<name>_v*" (or "<name>*" if the name already ends with "_v")
  std::vector<std::string> patterns(nPaths);
  for (size_t p = 0; p < nPaths; ++p) {
    const std::string &path = HLTPaths_[p];
    const bool hasV = path.size() >= 2 && path.compare(path.size() - 2, 2, "_v") == 0;
    patterns[p] = hasV ? path + "*" : path + "_v*";
  }

  // Unpacked trigger objects
  std::vector<pat::TriggerObjectStandAlone> objs;
  objs.reserve(triggerObjects->size());
  for (const auto &obj : *triggerObjects) {
    objs.push_back(obj);
    objs.back().unpackNamesAndLabels(iEvent, *triggerBits);
  }

  std::vector<std::vector<int>> fires(nMuons, std::vector<int>(nPaths, 0));
  std::vector<std::vector<float>> DR(nMuons, std::vector<float>(nPaths, 999.f));
  std::vector<std::vector<float>> DPT(nMuons, std::vector<float>(nPaths, 999.f));

  struct Pair {
    float dr;
    size_t iMu, iObj;
  };
  for (size_t p = 0; p < nPaths; ++p) {
    std::vector<size_t> pathObjs;
    for (size_t o = 0; o < objs.size(); ++o)
      if (objs[o].hasPathName(patterns[p], true, true))
        pathObjs.push_back(o);
    if (pathObjs.empty())
      continue;

    std::vector<Pair> pairs;
    for (size_t m = 0; m < nMuons; ++m)
      for (size_t o : pathObjs) {
        const float dr = reco::deltaR(muons->at(m), objs[o]);
        if (dr < maxdR_)
          pairs.push_back({dr, m, o});
      }
    std::sort(pairs.begin(), pairs.end(), [](const Pair &a, const Pair &b) { return a.dr < b.dr; });

    std::vector<bool> muUsed(nMuons, false), objUsed(objs.size(), false);
    for (const auto &pr : pairs) {
      if (muUsed[pr.iMu] || objUsed[pr.iObj])
        continue;
      muUsed[pr.iMu] = objUsed[pr.iObj] = true;
      fires[pr.iMu][p] = 1;
      DR[pr.iMu][p] = pr.dr;
      DPT[pr.iMu][p] = (objs[pr.iObj].pt() - muons->at(pr.iMu).pt()) / objs[pr.iObj].pt();
      if (debug)
        std::cout << HLTPaths_[p] << ": muon " << pr.iMu << " -> object " << pr.iObj << " dR=" << pr.dr << std::endl;
    }
  }

  for (size_t iMuo = 0; iMuo < nMuons; ++iMuo) {
    const pat::Muon &muon = muons->at(iMuo);
    if (!muon_selection_(muon))
      continue;  // selection cuts
    const reco::TransientTrack muonTT((*(muon.bestTrack())), &bField);
    if (!muonTT.isValid())
      continue;

    // Legacy summary: best-dR matched path
    int isTrig = 0;
    float bestDR = -1.f, bestDPT = 10000.f;
    for (size_t p = 0; p < nPaths; ++p) {
      if (!fires[iMuo][p])
        continue;
      if (!isTrig || DR[iMuo][p] < bestDR) {
        bestDR = DR[iMuo][p];
        bestDPT = DPT[iMuo][p];
      }
      isTrig = 1;
    }

    pat::Muon muonCopy(muon);
    muonCopy.addUserInt("isTriggering", isTrig);
    allmuons_out->push_back(muonCopy);

    muons_out->emplace_back(muon);
    auto &out = muons_out->back();
    out.addUserInt("isTriggering", isTrig);
    out.addUserFloat("trgDR", bestDR);
    out.addUserFloat("trgDPT", bestDPT);
    out.addUserInt("looseId", 0);
    for (size_t p = 0; p < nPaths; ++p) {
      out.addUserInt(HLTPaths_[p], fires[iMuo][p]);
      out.addUserFloat(HLTPaths_[p] + "_dR", DR[iMuo][p]);
      out.addUserFloat(HLTPaths_[p] + "_dPt", DPT[iMuo][p]);
    }

    trans_muons_out->emplace_back(muonTT);
  }

  iEvent.put(std::move(allmuons_out), "AllMuons");
  iEvent.put(std::move(muons_out), "SelectedMuons");
  iEvent.put(std::move(trans_muons_out), "SelectedTransientMuons");
}

DEFINE_FWK_MODULE(MuonTriggerSelector);