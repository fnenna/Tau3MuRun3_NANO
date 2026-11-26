import glob
import argparse
import pandas as pd
import numpy as np  # Fornp.arange

patterns = {
    "signal": {
        # signal MC: one sample per tau mother (Ds, Bu, Bd), era = MC_era of Runs.json
        True:  {"2024": "/lustre/cms/store/user/fnenna/*toTau-Tauto3Mu_Fil-3Mu_TuneCP5_13p6TeV_pythia8-evtgen/SkimTau3mu_2024_{era}_Mini_v4/261113_*/*/tau3mu_output_MC_*.root", "2025": "/path/to/mc/signal/2025/*"},
        False: {"2024": "/path/to/data/signal/2024/{era}/{stream}/*", "2025": "/lustre/cms/store/user/fnenna/ParkingDoubleMuonLowMass0/SkimTau3mu_2025eraB_stream0_Mini_v4/260717_*/00*/tau3mu_output_Data_*.root"}
    },
    "control": {
        True:  {"2023":"/lustre/cms/store/user/fnenna/DstoPhiPi_Phito2Mu_MuFilter_TuneCP5_13p6TeV_pythia8-evtgen/SkimDsPhiPi_2023_MC_DsPhiPi_{era}_Mini_v4/260920_*/*/dsphipi_output_MC_*.root", "2024": "/lustre/cms/store/user/fnenna/DstoPhiPi-Phito2Mu_Fil-Mu_TuneCP5_13p6TeV_pythia8-evtgen/SkimDsPhiPi_2024_MC_DsPhiPi_Mini_v4/261111_185111/0000/*.root", "2025": "/lustre/cms/store/user/fnenna/DstoPhiPi-Phito2Mu_Fil-Mu_TuneCP5_13p6TeV_pythia8-evtgen/SkimDsPhiPi_2025_MC_DsPhiPi_Mini_v4/260722_*/00*/dsphipi_output_MC_*.root"},
        False: {#"2024": "/lustre/cms/store/user/fnenna/ParkingDoubleMuonLowMass{stream}/SkimDsPhiPi_2024era{era}_stream{stream}_Mini_v4/260723_*/00*/dsphipi_output_Data_*.root",
                "2023": "/lustre/cms/store/user/fnenna/ParkingDoubleMuonLowMass{stream}/SkimDsPhiPi_2023era{era}*_stream{stream}_Mini_v4/260916_*/00*/dsphipi_output_Data_*.root",
                "2024": "/lustre/cms/store/user/fnenna/ParkingDoubleMuonLowMass{stream}/SkimDsPhiPi_2024era{era}_stream{stream}_Mini_v4/26111*_*/00*/dsphipi_output_Data_*.root",
                "2025": "/lustre/cms/store/user/fnenna/ParkingDoubleMuonLowMass{stream}/SkimDsPhiPi_2025era{era}_stream{stream}_Mini_v4/260714*/00*/dsphipi_output_Data_*.root"}
    }
}

parser = argparse.ArgumentParser(
    description="Create a csv files with the paths of the files to be processed for a given year and era."
)

parser.add_argument("--year", type=str, required=True, choices=["2023","2024", "2025"], help="The year to process (2024 or 2025)")
parser.add_argument("--type", type=str, required=True, choices=["signal", "control"], help="The type of data to process (signal or control)")
parser.add_argument("--isMC", action="store_true", help="Flag to indicate if the data is Monte Carlo")
parser.add_argument("--era", type=str, default=None, help="The specific era to process (optional, e.g., B, C, D...)")
parser.add_argument("--out-flag", type=str, default=None, help="flag to add at the end fo the -csv file name")
args = parser.parse_args()
print(args.out_flag)
eras_dic = {
    #"2024": ["C", "D", "E", "F", "G", "H", "I"],
    "2023": ["B", "C", "D"],
    "2024": ["C", "D", "E", "F", "G", "H", "I","I-v2", "I-v3"],
    "2025": ["B", "C-v1", "C-v2", "D", "E", "F-v1", "F-v2", "G"]
}

MCeras_dic = {
    "2023": ["pre", "post"],
    "2024": ["X"],
    "2025": ["X"],
    "2026": ["X"]
}

# signal MC: one "era" per tau mother (same names as MC_era in Tau3muNANO/crab_submission/Runs.json)
MCeras_signal_dic = {
    "2024": ["MC_Ds", "MC_Bu", "MC_Bd"],
}

if args.era:
    if args.era in eras_dic[args.year]:
        eras_to_process = [args.era]
    else:
        parser.error(f"Era '{args.era}' is not valid for year {args.year}. Choose from: {eras_dic[args.year]}")
else:
    eras_to_process = eras_dic[args.year]

streams = np.arange(0, 8) 
chunk_size = 100 
threshold = 20 

data_list = []
year = args.year

if not args.isMC:
    for era in eras_to_process:
        for stream in streams:
            raw_pattern = patterns[args.type][args.isMC][args.year]
            # only for stream 5, to add era I-v2 (these data should probably be reprocessed)
            if stream == 5 and era == "I-v2":
                pattern = "/lustre/cms/store/user/fnenna/ParkingDoubleMuonLowMass5/SkimDsPhiPi_2024eraI-v2_stream0_Mini_v4/261111_*/0000/dsphipi_output_Data_*.root"
            elif stream == 6 and era == "I-v2":
                pattern = "/lustre/cms/store/user/fnenna/ParkingDoubleMuonLowMass6/SkimDsPhiPi_2024eraI-v2_stream1_Mini_v4/261111_*/0000/dsphipi_output_Data_*.root"
            elif stream == 7 and era == "I-v3":
                pattern = "/lustre/cms/store/user/fnenna/ParkingDoubleMuonLowMass7/SkimDsPhiPi_2024eraI-v3_stream5_Mini_v4/261111_*/0000/dsphipi_output_Data_*.root"
            else:
                pattern = raw_pattern.format(era=era, stream=stream)
            files = sorted(glob.glob(pattern))
            total_files = len(files)
            
            if total_files == 0:
                continue

            for i, file_path in enumerate(files):
                group_id = i // chunk_size
                num_groups = total_files // chunk_size
                remainder = total_files % chunk_size
                
                if remainder <= threshold and num_groups > 0:
                    if group_id >= num_groups:
                        group_id = num_groups - 1
                
                data_list.append({
                    "year": year,
                    "era": era,
                    "stream": stream,
                    "group": group_id,
                    "path": file_path
                })
else:
    #era = "X" #placeholder for era when processing MC
    eras = MCeras_signal_dic.get(args.year, MCeras_dic[args.year]) if args.type == "signal" else MCeras_dic[args.year]
    if len(eras) > 1:
        for era in eras:
            print(f"Processing era: {era}")
            raw_pattern = patterns[args.type][args.isMC][args.year]
            pattern = raw_pattern.format(era=era, stream=0)
            print(f"Using pattern: {pattern}")
            files = sorted(glob.glob(pattern))
            total_files = len(files)
            
            if total_files == 0:
                continue

            for i, file_path in enumerate(files):
                group_id = i // chunk_size
                num_groups = total_files // chunk_size
                remainder = total_files % chunk_size
                
                if remainder <= threshold and num_groups > 0:
                    if group_id >= num_groups:
                        group_id = num_groups - 1
                
                data_list.append({
                    "year": year,
                    "era": era,
                    "stream": 0,
                    "group": group_id,
                    "path": file_path
                })
    else:
        era = eras[0]
        stream = 0
        raw_pattern = patterns[args.type][args.isMC][args.year]
        pattern = raw_pattern.format(era=era, stream=stream)
        files = sorted(glob.glob(pattern))
        total_files = len(files)
        
        if total_files == 0:
            exit(f"No files found for the given pattern: {pattern}")

        for i, file_path in enumerate(files):
            group_id = i // chunk_size
            num_groups = total_files // chunk_size
            remainder = total_files % chunk_size
            
            if remainder <= threshold and num_groups > 0:
                if group_id >= num_groups:
                    group_id = num_groups - 1
            
            data_list.append({
                "year": year,
                "era": era,
                "stream": stream,
                "group": group_id,
                "path": file_path
            })

df = pd.DataFrame(data_list)
if args.era:
    output_name = f"filePaths_{args.type}_{'MC' if args.isMC else 'Data'}_{args.year}_era{args.era}.csv"
else:
    output_name = f"filePaths_{args.type}_{'MC' if args.isMC else 'Data'}_{args.year}_{args.out_flag}.csv"
    print(f"Output file name: {output_name}")
df.to_csv(output_name, index=False)

if not df.empty:
    summary = df.groupby(['year', 'era', 'stream', 'group']).size().reset_index(name='file_count')
    print("Grouping synthesis:")
    print(summary)