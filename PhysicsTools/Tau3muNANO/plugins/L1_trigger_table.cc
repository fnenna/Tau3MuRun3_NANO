#include "FWCore/Framework/interface/Frameworkfwd.h"
#include "FWCore/Framework/interface/stream/EDProducer.h"
#include "FWCore/Framework/interface/Event.h"
#include "FWCore/ParameterSet/interface/ParameterSet.h"
#include "DataFormats/NanoAOD/interface/FlatTable.h"
#include "DataFormats/L1TGlobal/interface/GlobalAlgBlk.h"
#include "DataFormats/Common/interface/TriggerResults.h"
#include "FWCore/Common/interface/TriggerNames.h"
#include "CondFormats/DataRecord/interface/L1TUtmTriggerMenuRcd.h"
#include "CondFormats/L1TObjects/interface/L1TUtmTriggerMenu.h"
#include "FWCore/Framework/interface/ESHandle.h"

class myTriggerTableProducer : public edm::stream::EDProducer<> {
public:
    explicit myTriggerTableProducer(const edm::ParameterSet& iConfig) :
        l1Token_(consumes<GlobalAlgBlkBxCollection>(iConfig.getParameter<edm::InputTag>("l1Src"))),
        hltToken_(consumes<edm::TriggerResults>(iConfig.getParameter<edm::InputTag>("hltSrc"))),
        utmToken_(esConsumes<L1TUtmTriggerMenu, L1TUtmTriggerMenuRcd>()),
        name_(iConfig.getParameter<std::string>("name")),
        doc_(iConfig.getParameter<std::string>("doc")),
        extension_(iConfig.getParameter<bool>("extension")),
        l1Seeds_(iConfig.getParameter<std::vector<std::string>>("l1Seeds")),
        saveInitial_(iConfig.existsAs<bool>("saveInitial") ? iConfig.getParameter<bool>("saveInitial") : false),
        hltPaths_(iConfig.getParameter<std::vector<std::string>>("hltPaths")) {
        produces<nanoaod::FlatTable>();
    }

    void produce(edm::Event& iEvent, const edm::EventSetup& iSetup) override {
        // --- L1 Logic ---
        auto const& l1Results = iEvent.get(l1Token_);
        auto const& menuHandle = iSetup.getHandle(utmToken_);
        const L1TUtmTriggerMenu* menu = menuHandle.isValid() ? menuHandle.product() : nullptr;

        // Final = after prescale (what actually fired the trigger);
        // Initial = before prescale (to emulate in the MC the same logic as in data)
        std::vector<bool> l1Decisions, l1DecisionsInitial;
        if (!l1Results.isEmpty(0)) {
            l1Decisions = l1Results.at(0, 0).getAlgoDecisionFinal();
            l1DecisionsInitial = l1Results.at(0, 0).getAlgoDecisionInitial();
        }

        // --- HLT Logic ---
        auto const& hltResults = iEvent.get(hltToken_);
        auto const& hltNames = iEvent.triggerNames(hltResults);

        // Create Table
        auto tab = std::make_unique<nanoaod::FlatTable>(1, name_, true, extension_); 
        tab->setDoc(doc_);

        // Fill L1 Seeds
        // Seed not in the menu of the run -> bit = 0
        for (const auto& seedName : l1Seeds_) {
            uint8_t pass = 0, passInitial = 0;
            if (menu && !l1Decisions.empty()) {
                auto const& algoMap = menu->getAlgorithmMap();
                auto it = algoMap.find(seedName);
                if (it != algoMap.end()) {
                    unsigned int index = it->second.getIndex();
                    if (index < l1Decisions.size()) pass = (l1Decisions[index] ? 1 : 0);
                    if (index < l1DecisionsInitial.size()) passInitial = (l1DecisionsInitial[index] ? 1 : 0);
                }
            }
            tab->addColumnValue<uint8_t>(seedName, pass, "L1 bit (after prescale): " + seedName);
            if (saveInitial_)
                tab->addColumnValue<uint8_t>(seedName + "_initial", passInitial, "L1 bit (before prescale): " + seedName);
        }

        // Fill HLT Paths
        for (const auto& pathName : hltPaths_) {
            uint8_t pass = 0;
            // Look up the path (resolves the name if the full name is given)
            unsigned int index = hltNames.triggerIndex(pathName);
            
            if (index < hltNames.size()) {
                pass = hltResults.accept(index) ? 1 : 0;
            } else {
                // Not found by exact name: match the versioned name. A name without the version
                // suffix is matched as <name>_v<digits>, so that e.g. HLT_DoubleMu3_Trk_Tau3mu does not
                // also match HLT_DoubleMu3_Trk_Tau3mu_NoL1Mass_v*.
                const bool hasV = pathName.size() >= 2 && pathName.compare(pathName.size() - 2, 2, "_v") == 0;
                const std::string prefix = hasV ? pathName : pathName + "_v";
                for (unsigned int i = 0; i < hltNames.size(); ++i) {
                    const std::string& name = hltNames.triggerName(i);
                    if (name.compare(0, prefix.size(), prefix) != 0) continue;
                    if (name.find_first_not_of("0123456789", prefix.size()) != std::string::npos) continue;
                    if (hltResults.accept(i)) pass = 1;
                }
            }
            tab->addColumnValue<uint8_t>(pathName, pass, "HLT bit: " + pathName);
        }

        iEvent.put(std::move(tab));
    }

private:
    const edm::EDGetTokenT<GlobalAlgBlkBxCollection> l1Token_;
    const edm::EDGetTokenT<edm::TriggerResults> hltToken_;
    const edm::ESGetToken<L1TUtmTriggerMenu, L1TUtmTriggerMenuRcd> utmToken_;
    const std::string name_;
    const std::string doc_;
    const bool extension_;
    const std::vector<std::string> l1Seeds_;
    const bool saveInitial_;
    const std::vector<std::string> hltPaths_;
};

#include "FWCore/Framework/interface/MakerMacros.h"
DEFINE_FWK_MODULE(myTriggerTableProducer);