
#include <algorithm>
#include <limits>

#include "DataFormats/Common/interface/View.h"
#include "DataFormats/HepMCCandidate/interface/GenParticle.h"
#include "DataFormats/VertexReco/interface/Vertex.h"
#include "DataFormats/VertexReco/interface/VertexFwd.h"
#include "FWCore/Framework/interface/Event.h"
#include "FWCore/Framework/interface/global/EDProducer.h"
#include "FWCore/ParameterSet/interface/ConfigurationDescriptions.h"
#include "FWCore/ParameterSet/interface/ParameterSet.h"
#include "FWCore/ParameterSet/interface/ParameterSetDescription.h"
#include "FWCore/Utilities/interface/InputTag.h"
#include "TrackingTools/IPTools/interface/IPTools.h"
#include "TrackingTools/Records/interface/TransientTrackRecord.h"
#include "TrackingTools/TransientTrack/interface/TransientTrackBuilder.h"
#include "helper.h"

namespace {
  // Heavy-flavour hadron codes (also excited states, e.g. 10431): meson digit = (|pdg|/100)%10,
  // baryon digit = (|pdg|/1000)%10
  bool isCharmHadron(int pdg) {
    pdg = std::abs(pdg);
    return ((pdg / 100) % 10 == 4) || ((pdg / 1000) % 10 == 4);
  }
  bool isBeautyHadron(int pdg) {
    pdg = std::abs(pdg);
    return ((pdg / 100) % 10 == 5) || ((pdg / 1000) % 10 == 5);
  }

  // Origin of a gen-matched muon, walking up the ancestors kept in the pruned gen collection.
  //   0 = no gen match
  //   1 = from a Ds (431) with no b-hadron ancestor   (prompt Ds: Ds -> phi pi, Ds -> tau nu, ...)
  //   2 = with a b-hadron ancestor                     (non-prompt: B -> Ds X, B -> tau nu, ...)
  //   3 = other
  //   4 = from a D+ (411) with no b-hadron ancestor   (e.g. D+ -> phi pi, D+ -> tau nu)
  // Unlike the previous version, no intermediate phi is required, so that the muons of the
  // tau -> 3mu signal (Ds -> tau -> mu) are classified as well.
  struct GenInfo {
    int origin = 0, motherPdgId = 0, gMotherPdgId = 0, hfAncestorPdgId = 0;
  };
  GenInfo getGenInfo(const reco::GenParticleRef& gen) {
    GenInfo info;
    if (gen.isNull()) return info;
    const reco::Candidate* mother = gen->mother();
    if (mother) {
      info.motherPdgId = mother->pdgId();
      if (mother->mother()) info.gMotherPdgId = mother->mother()->pdgId();
    }
    bool foundDs = false, foundDp = false, foundB = false;
    while (mother != nullptr) {
      const int pdg = mother->pdgId();
      if (info.hfAncestorPdgId == 0 && (isCharmHadron(pdg) || isBeautyHadron(pdg))) info.hfAncestorPdgId = pdg;
      if (std::abs(pdg) == 431) foundDs = true;
      if (std::abs(pdg) == 411) foundDp = true;
      if (isBeautyHadron(pdg)) { foundB = true; break; }
      mother = mother->mother();
    }
    if (foundB) info.origin = 2;
    else if (foundDs) info.origin = 1;
    else if (foundDp) info.origin = 4;
    else info.origin = 3;
    return info;
  }
}

template <typename PATOBJ>
class MatchEmbedder : public edm::global::EDProducer<> {
  // perhaps we need better structure here (begin run etc)

public:
  explicit MatchEmbedder(const edm::ParameterSet &cfg)
      : src_{consumes<PATOBJCollection>(cfg.getParameter<edm::InputTag>("src"))},
        matching_{
            consumes<edm::Association<reco::GenParticleCollection> >(cfg.getParameter<edm::InputTag>("matching"))} {
    produces<PATOBJCollection>();
  }

  ~MatchEmbedder() override {}

  void produce(edm::StreamID, edm::Event &, const edm::EventSetup &) const override;

private:
  typedef std::vector<PATOBJ> PATOBJCollection;
  const edm::EDGetTokenT<PATOBJCollection> src_;
  const edm::EDGetTokenT<edm::Association<reco::GenParticleCollection> > matching_;
};

template <typename PATOBJ>
void MatchEmbedder<PATOBJ>::produce(edm::StreamID, edm::Event &evt, edm::EventSetup const &iSetup) const {
  // input
  edm::Handle<PATOBJCollection> src;
  evt.getByToken(src_, src);

  edm::Handle<edm::Association<reco::GenParticleCollection> > matching;
  evt.getByToken(matching_, matching);

  size_t nsrc = src->size();
  // output
  std::unique_ptr<PATOBJCollection> out(new PATOBJCollection());
  out->reserve(nsrc);

  for (unsigned int i = 0; i < nsrc; ++i) {
    edm::Ptr<PATOBJ> ptr(src, i);
    reco::GenParticleRef match = (*matching)[ptr];
    out->emplace_back(src->at(i));
    const GenInfo info = getGenInfo(match);
    out->back().addUserInt("mcMatch", match.isNonnull() ? match->pdgId() : 0);
    out->back().addUserInt("genOrigin", info.origin);
    // index of the matched particle in the GenPart table (same pruned collection), -1 if none
    out->back().addUserInt("genPartIdx", match.isNonnull() ? (int)match.key() : -1);
    out->back().addUserInt("genMotherPdgId", info.motherPdgId);
    out->back().addUserInt("genGMotherPdgId", info.gMotherPdgId);
    out->back().addUserInt("genHFAncestorPdgId", info.hfAncestorPdgId);
  }

  // adding label to be consistent with the muon and track naming
  evt.put(std::move(out));
}

#include "DataFormats/PatCandidates/interface/Muon.h"
typedef MatchEmbedder<pat::Muon> MuonMatchEmbedder;

#include "DataFormats/PatCandidates/interface/Electron.h"
typedef MatchEmbedder<pat::Electron> ElectronMatchEmbedder;

#include "DataFormats/PatCandidates/interface/CompositeCandidate.h"
typedef MatchEmbedder<pat::CompositeCandidate> CompositeCandidateMatchEmbedder;

#include "FWCore/Framework/interface/MakerMacros.h"
DEFINE_FWK_MODULE(MuonMatchEmbedder);
DEFINE_FWK_MODULE(ElectronMatchEmbedder);
DEFINE_FWK_MODULE(CompositeCandidateMatchEmbedder);