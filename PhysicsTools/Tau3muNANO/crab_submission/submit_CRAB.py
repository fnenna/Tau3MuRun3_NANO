import subprocess, json, time, os, argparse

TAG = "Mini_v5"


def already_submitted(dir_name, request_name):
    """True if crab_projects/crab_<request_name> holds a task delivered to the CRAB server.
    A project dir without the success message (interrupted submission) is renamed away so that
    crab submit can recreate it."""
    proj = os.path.join(dir_name, "crab_projects", f"crab_{request_name}")
    if not os.path.isdir(proj):
        return False
    log = os.path.join(proj, "crab.log")
    if os.path.isfile(log) and "Success: Your task has been delivered" in open(log, errors="ignore").read():
        print(f"SKIP (already submitted): {proj}")
        return True
    bad = proj + time.strftime(".incomplete_%Y%m%d_%H%M%S")
    print(f"Incomplete project dir moved to {bad}, resubmitting")
    os.rename(proj, bad)
    return False

if __name__ == "__main__":
    argparser = argparse.ArgumentParser()
    argparser.add_argument("--year", required=True, type=str, help="Year of the dataset")
    argparser.add_argument("--era", type=str, default=None, help="Era of the dataset")
    argparser.add_argument("--MCera", type=str, default=None, help="MC Era of the dataset")
    argparser.add_argument("--channel", required=True, choices=["signal", "control"], help="Select 'signal' or 'control'")
    args = argparser.parse_args()
    
    year = args.year
    era = args.era
    MCera = args.MCera
    channel = args.channel

    # Directory name and config file
    suffix = era if era else MCera
    dir_name = f"{year}_era{suffix}_{channel}"
    channel_name = "Tau3mu" if channel == "signal" else "DsPhiPi"
    config_file = "test_Tau3Mu_cfg.py" if channel == "signal" else "test_DsPhiPi_cfg.py"
    
    if (MCera==None) and (era==None):
        exit()

    with open("Runs.json", "r") as file:
        data = json.load(file)[year]

    # --- case: isMC = False ---
    if era != None:
        era_index = data["Eras"].index(era) if era in data["Eras"] else None
        if era_index == None:
            print(f"WARNING: {era} is not in the list of eras. Please check.")
            exit()
            
        globaltag = data["GTs"][era_index]
        golden_json = data["golden_json"][era_index]

        with open(f"datasets/datasets_{year}_{era}.txt", "r") as filetxt:
            righe = [riga.strip() for riga in filetxt]

        command = f"""
        directory="$PWD";
        pathtoskimfile="$directory/../test"; 
        mkdir -p "{dir_name}"; 
        echo "Data {year} - era {era} - channel {channel} is selected"; 
        
        path_cfg="$directory/{dir_name}/PatAndTree_cfg.py";
        
        cp "$pathtoskimfile/{config_file}" "$path_cfg";
        
        sed -i "s#140X_dataRun3_v4#{globaltag}#g" "$path_cfg";
        sed -i "s#options.register('isMC', True#options.register('isMC', False#g" "$path_cfg";

        cp templates/report.sh "{dir_name}/report.sh";
        cp templates/status.sh "{dir_name}/status.sh";
        cp templates/resubmit.sh "{dir_name}/resubmit.sh";
        cd "{dir_name}";
        sed -i "s#YEAR#{year}#g" *.sh;
        sed -i "s#ERANAME#{era}#g" *.sh;
        sed -i "s#CHANNELNAME#{channel_name}#g" *.sh;
        cd ..;
        cp templates/submit.sh "{dir_name}/submit.sh";
        """
        subprocess.run(command, shell=True, check=True)

        for i, dataset in enumerate(righe):
            if already_submitted(dir_name, f"Skim{channel_name}_{year}era{era}_stream{i}_{TAG}"):
                continue
            command = f"""
            directory="$PWD";
            path="$directory/{dir_name}/PatAndTree_cfg.py";
            cp templates/CRAB_template.py "{dir_name}/CRAB_stream_{i}.py";
            sed -i "s#CHANNELNAME#{channel_name}#g" "{dir_name}/CRAB_stream_{i}.py";
            sed -i "s#YEAR#{year}#g" "{dir_name}/CRAB_stream_{i}.py";
            sed -i "s#ERANAME#{era}#g" "{dir_name}/CRAB_stream_{i}.py";
            sed -i "s#NUMBER#{i}#g" "{dir_name}/CRAB_stream_{i}.py";
            sed -i "s#DATASET_NAME#{dataset}#g" "{dir_name}/CRAB_stream_{i}.py";
            sed -i "s#FILE_TO_SUBMIT_PATH#$path#g" "{dir_name}/CRAB_stream_{i}.py";
            sed -i "s#GOLDEN_JSON_PATH#{golden_json}#g" "{dir_name}/CRAB_stream_{i}.py";
            cd "{dir_name}";
            crab submit -c "CRAB_stream_{i}.py";
            cd ..;
            """
            if subprocess.run(command, shell=True).returncode != 0:
                print(f"WARNING: crab submit failed for {dir_name} stream {i}")

    # --- case: isMC = True ---
    elif MCera != None:
        era_index = data["MC_era"].index(MCera) if MCera in data["MC_era"] else None
        if era_index == None:
            print(f"WARNING: {MCera} is not in the list of MC_eras. Please check.")
            exit()
            
        # The MC sample must match the channel: DsPhiPi MC only with
        # --channel control, all the others (tau->3mu signal: Ds, Bu, Bd) only with --channel signal
        is_control_sample = "DsPhiPi" in MCera
        if (channel == "control") != is_control_sample:
            print(f"SKIP: {MCera} is not a sample of the '{channel}' channel")
            exit()

        if already_submitted(dir_name, f"Skim{channel_name}_{year}_{MCera}_{TAG}"):
            exit()
        MC_input_type = data["MC_input_type"][era_index]
        globaltag = data["MC_GTs"][era_index]
        MC_datasets = data["MC_datasets"][era_index]


        command = f"""
        directory="$PWD";
        pathtoskimfile="$directory/../test";
        mkdir -p "{dir_name}"; 
        echo "MC {year} - {MCera} is selected"; 
        
        path_cfg="$directory/{dir_name}/PatAndTree_cfg.py";
        cp "$pathtoskimfile/{config_file}" "$path_cfg";
        
        # Replace with Global Tag MC
        sed -i "s#140X_mcRun3_2024_realistic_v26#{globaltag}#g" "$path_cfg";
        
        # Force isMC = True
        sed -i "s#options.register('isMC', False#options.register('isMC', True#g" "$path_cfg";
        """
        subprocess.run(command, shell=True, check=True)

        command = f"""
        directory="$PWD";
        path="$directory/{dir_name}/PatAndTree_cfg.py";
        cp templates/CRAB_template_MC.py "{dir_name}/CRAB_MC.py";
        sed -i "s#CHANNELNAME#{channel_name}#g" "{dir_name}/CRAB_MC.py";
        sed -i "s#YEAR#{year}#g" "{dir_name}/CRAB_MC.py";
        sed -i "s#ERANAME#{MCera}#g" "{dir_name}/CRAB_MC.py";
        sed -i "s#DATASET_NAME#{MC_datasets}#g" "{dir_name}/CRAB_MC.py";
        sed -i "s#FILE_TO_SUBMIT_PATH#$path#g" "{dir_name}/CRAB_MC.py";
        sed -i "s#INPUT_TYPE#{MC_input_type}#g" "{dir_name}/CRAB_MC.py";
        
        # helper scripts for the MC task (same requestName as the template)
        crab_dir="crab_projects/crab_Skim{channel_name}_{year}_{MCera}_Mini_v5";
        echo "crab status -d $crab_dir" > "{dir_name}/status.sh";
        echo "crab resubmit -d $crab_dir" > "{dir_name}/resubmit.sh";
        echo "crab report -d $crab_dir" > "{dir_name}/report.sh";

        cd "{dir_name}";
        crab submit -c "CRAB_MC.py";
        cd ..;
        """
        subprocess.run(command, shell=True, check=True)
