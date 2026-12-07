; Inno Setup 6.4+ script shared by both apps. Everything happens inside the wizard:
; no console windows. Pages:
;   Welcome -> Licence -> Your PC -> Speech models -> Writing assistant -> Options -> Ready
;   -> Installing (files) -> Downloading (live progress bars) -> Setting up (progress bar) -> Finish
;
;   iscc /DProfile=ers      installer\setup.iss   -> dist\ERS-Dictate-Setup.exe
;   iscc /DProfile=whiskers installer\setup.iss   -> dist\Whiskers-Setup.exe
; Needs installer\uv.exe next to this file (the build workflow downloads it).

#ifndef Profile
  #define Profile "ers"
#endif
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

#if Profile == "ers"
  #define AppName "ERS Dictate"
  #define Publisher "Executive Reporting Service"
  #define OutName "ERS-Dictate-Setup"
  #define AppGuid "{{6E1B3C52-0E7B-4F3A-9C1E-6F2C1A9D4E01}"
  #define Purpose "office dictation, emails, notes and AI prompts"
#else
  #define AppName "Whiskers"
  #define Publisher "CJPaws"
  #define OutName "Whiskers-Setup"
  #define AppGuid "{{C3A8F0D9-1B6E-4C2A-8E5B-7D9F2E4A6B02}"
  #define Purpose "talking to your computer and building cat stories"
#endif

#define HF "https://huggingface.co/"

[Setup]
AppId={#AppGuid}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#Publisher}
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename={#OutName}
SetupIconFile=..\app\assets\{#Profile}.ico
UninstallDisplayIcon={app}\app\assets\{#Profile}.ico
WizardStyle=modern
WizardSizePercent=110
WizardImageFile=art\{#Profile}-side.bmp
WizardSmallImageFile=art\{#Profile}-small.bmp
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
LicenseFile=licence-{#Profile}.txt

[Messages]
WelcomeLabel2=This will install [name] on your computer - {#Purpose}.%n%nEverything runs on this PC: your voice never leaves it. Setup checks your hardware and picks the best speech model for it, with or without a graphics card.%n%nAllow 5-20 minutes, depending on your internet speed.

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"
Name: "startup";     Description: "Start {#AppName} when I sign in to Windows"; Flags: unchecked

[Files]
Source: "..\app\*";            DestDir: "{app}\app"; Flags: recursesubdirs ignoreversion; Excludes: "__pycache__\*,*.pyc"
Source: "..\requirements.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "bootstrap.ps1";       DestDir: "{app}"; Flags: ignoreversion
Source: "uv.exe";              DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}";       Filename: "{app}\env\Scripts\pythonw.exe"; Parameters: "-m app.main --profile {#Profile}"; WorkingDir: "{app}"; IconFilename: "{app}\app\assets\{#Profile}.ico"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\env\Scripts\pythonw.exe"; Parameters: "-m app.main --profile {#Profile}"; WorkingDir: "{app}"; IconFilename: "{app}\app\assets\{#Profile}.ico"; Tasks: desktopicon
Name: "{userstartup}\{#AppName}"; Filename: "{app}\env\Scripts\pythonw.exe"; Parameters: "-m app.main --profile {#Profile}"; WorkingDir: "{app}"; IconFilename: "{app}\app\assets\{#Profile}.ico"; Tasks: startup

[Run]
Filename: "{app}\env\Scripts\pythonw.exe"; Parameters: "-m app.main --profile {#Profile}"; WorkingDir: "{app}"; Description: "Start {#AppName} now"; Flags: postinstall nowait skipifsilent; Check: EngineReady

[UninstallDelete]
Type: filesandordirs; Name: "{app}\env"
Type: filesandordirs; Name: "{localappdata}\{#AppName}\models"

[Code]
const
  NV = 4;   { number of Bark variants }

var
  { hardware }
  RamGB, VramGB, ComputeCap: Double;
  CpuName, GpuNames, NpuName: String;
  HasCuda: Boolean;
  RecIdx: Integer;
  RecWhy, LlmOffice, LlmCreative: String;
  LlmMB: Integer;
  { pages }
  HwPage, ModelPage, AsstPage: TWizardPage;
  ModelList: TNewCheckListBox;
  TotalLabel: TNewStaticText;
  AsstCheck: TNewCheckBox;
  DownloadPage: TDownloadWizardPage;
  SetupPage: TOutputProgressWizardPage;
  { results }
  Failures: String;
  EngineOK: Boolean;
  { variant tables }
  VKey, VName, VDesc, VRepo1, VRepo2: array[0..3] of String;
  VMB: array[0..3] of Integer;

{ ---------------------------------------------------------------- helpers }
function WmiQuery(const Query, Prop: String): String;
var Locator, Service, Items, Item, V: Variant; I: Integer; S: String;
begin
  Result := '';
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Service := Locator.ConnectServer('.', 'root\CIMV2');
    Items := Service.ExecQuery(Query);
    for I := 0 to Items.Count - 1 do
    begin
      Item := Items.ItemIndex(I);
      V := Item.Properties_.Item(Prop).Value;
      if VarIsNull(V) or VarIsEmpty(V) then Continue;
      S := V;
      if Result <> '' then Result := Result + ', ';
      Result := Result + Trim(S);
    end;
  except
    Result := '';
  end;
end;

function ParseNum(S: String): Double;
begin
  StringChangeEx(S, ',', '.', True);
  try
    Result := StrToFloat(Trim(S));
  except
    Result := 0;
  end;
end;

procedure AddFail(const What: String);
begin
  if Failures <> '' then Failures := Failures + #13#10;
  Failures := Failures + '  - ' + What;
end;

function MakeLabel(Page: TWizardPage; Top: Integer; const Caption: String; Bold: Boolean): TNewStaticText;
begin
  Result := TNewStaticText.Create(Page);
  Result.Parent := Page.Surface;
  Result.Top := Top;
  Result.Width := Page.SurfaceWidth;
  Result.WordWrap := True;
  Result.AutoSize := True;
  Result.Caption := Caption;
  if Bold then Result.Font.Style := [fsBold];
end;

{ ---------------------------------------------------------------- hardware }
procedure DetectHardware;
var Res: TExecOutput; Line: String; P: Integer;
begin
  RamGB := ParseNum(WmiQuery('SELECT TotalPhysicalMemory FROM Win32_ComputerSystem', 'TotalPhysicalMemory')) / 1073741824.0;
  CpuName := WmiQuery('SELECT Name FROM Win32_Processor', 'Name');
  GpuNames := WmiQuery('SELECT Name FROM Win32_VideoController', 'Name');
  NpuName := WmiQuery('SELECT Name FROM Win32_PnPEntity WHERE Name LIKE ''%NPU%'' OR Name LIKE ''%AI Boost%''', 'Name');
  VramGB := 0; ComputeCap := 0; HasCuda := False;
  try
    if ExecAndCaptureOutput('nvidia-smi', '--query-gpu=memory.total,compute_cap --format=csv,noheader,nounits', '',
         SW_HIDE, ewWaitUntilTerminated, P, Res) and (P = 0) and (GetArrayLength(Res.StdOut) > 0) then
    begin
      Line := Res.StdOut[0];
      P := Pos(',', Line);
      if P > 0 then
      begin
        VramGB := ParseNum(Copy(Line, 1, P - 1)) / 1024.0;
        ComputeCap := ParseNum(Copy(Line, P + 1, Length(Line)));
        HasCuda := ComputeCap >= 5.0;
      end;
    end;
  except
    HasCuda := False;
  end;

  { 0 base, 1 plus, 2 clean, 3 pro }
  if HasCuda and (ComputeCap >= 8.0) and (VramGB >= 4) then
  begin RecIdx := 3; RecWhy := 'Your NVIDIA RTX graphics card can run the most accurate model quickly.'; end
  else if HasCuda then
  begin RecIdx := 2; RecWhy := 'A small, fast model on your NVIDIA graphics card.'; end
  else if RamGB >= 12 then
  begin RecIdx := 2; RecWhy := 'No usable graphics card or NPU, so the processor does the work. This model runs well on it.'; end
  else
  begin RecIdx := 0; RecWhy := 'No usable graphics card or NPU and limited memory, so the smallest model on the processor.'; end;

  { Writing models: phi4-mini follows instructions best (emails, prompts, notes);
    gemma3:4b writes most naturally (stories, posts). gemma3:1b is fast on any CPU. }
  if (RamGB >= 16) or (VramGB >= 6) then
  begin LlmOffice := 'phi4-mini'; LlmCreative := 'gemma3:4b'; LlmMB := 5900; end
  else if RamGB >= 8 then
  begin LlmOffice := 'gemma3:1b'; LlmCreative := 'gemma3:1b'; LlmMB := 806; end
  else
  begin LlmOffice := ''; LlmCreative := ''; LlmMB := 0; end;
end;

procedure InitVariants;
begin
  VKey[0] := 'base';  VName[0] := 'Bark 3.0';       VMB[0] := 163;  VDesc[0] := 'Smallest. Runs on any PC.';
  VKey[1] := 'plus';  VName[1] := 'Bark 3.0 Plus';  VMB[1] := 180;  VDesc[1] := 'More accurate, still small.';
  VKey[2] := 'clean'; VName[2] := 'Bark 3.0 Clean'; VMB[2] := 165;  VDesc[2] := 'Leaves out "um" and "uh" - best for dictation.';
  VKey[3] := 'pro';   VName[3] := 'Bark 3.0 Pro';   VMB[3] := 1254; VDesc[3] := 'Most accurate. Best with an NVIDIA RTX card; slow on a processor.';
  VRepo1[0] := 'ConwayResearch/Underdog-Bark-3.0';       VRepo2[0] := 'LoyalAI/Underdog-Bark-3.0';
  VRepo1[1] := 'ConwayResearch/Underdog-Bark-3.0-Plus';  VRepo2[1] := 'LoyalAI/Underdog-Bark-3.0-Plus';
  VRepo1[2] := 'ConwayResearch/Underdog-Bark-3.0-Clean'; VRepo2[2] := 'LoyalAI/Underdog-Bark-3.0-Clean';
  VRepo1[3] := 'ConwayResearch/Underdog-Bark-3.0-Pro';   VRepo2[3] := 'LoyalAI/Underdog-Bark-3.0-Pro';
end;

{ ---------------------------------------------------------------- pages }
function UseCpuOnly: Boolean;
begin
  Result := ModelList.Checked[NV + 2];   { the "Processor only" radio }
end;

function TorchMB: Integer;
begin
  if HasCuda and not UseCpuOnly then Result := 2500 else Result := 200;
end;

procedure UpdateTotal(Sender: TObject);
var I, MB: Integer;
begin
  MB := 350 + TorchMB;   { python + app packages + PyTorch }
  for I := 0 to NV - 1 do
    if ModelList.Checked[I] then MB := MB + VMB[I];
  if AsstCheck <> nil then
    if AsstCheck.Checked then MB := MB + 200 + LlmMB;
  TotalLabel.Caption := Format('Estimated download: about %.1f GB', [MB / 1000.0]);
end;

procedure CreatePages;
var T, I: Integer; S, Tag: String; L: TNewStaticText;
begin
  { Your PC }
  HwPage := CreateCustomPage(wpLicense, 'Your PC', 'Setup checked what this computer can run.');
  T := 0;
  L := MakeLabel(HwPage, T, 'Processor:  ' + CpuName, False); T := T + L.Height + 6;
  L := MakeLabel(HwPage, T, Format('Memory:  %.0f GB', [RamGB]), False); T := T + L.Height + 6;
  L := MakeLabel(HwPage, T, 'Graphics:  ' + GpuNames, False); T := T + L.Height + 6;
  if HasCuda then S := Format('NVIDIA CUDA:  yes  (%.0f GB, compute %.1f)', [VramGB, ComputeCap])
  else S := 'NVIDIA CUDA:  not available - the processor will be used. That''s fine.';
  L := MakeLabel(HwPage, T, S, False); T := T + L.Height + 6;
  if NpuName <> '' then S := 'NPU:  ' + NpuName + '  (found; Bark can''t use NPUs on Windows yet)'
  else S := 'NPU:  none found';
  L := MakeLabel(HwPage, T, S, False); T := T + L.Height + 18;
  L := MakeLabel(HwPage, T, 'Recommended:  ' + VName[RecIdx], True); T := T + L.Height + 4;
  L := MakeLabel(HwPage, T, RecWhy, False); T := T + L.Height + 18;
  MakeLabel(HwPage, T, 'You can change this on the next page.', False);

  { Speech models }
  ModelPage := CreateCustomPage(HwPage.ID, 'Speech models', 'Choose one or more Bark models. The recommended one is already ticked.');
  ModelList := TNewCheckListBox.Create(ModelPage);
  ModelList.Parent := ModelPage.Surface;
  ModelList.Width := ModelPage.SurfaceWidth;
  ModelList.Height := ScaleY(200);
  ModelList.Flat := True;
  for I := 0 to NV - 1 do
  begin
    Tag := '';
    if I = RecIdx then Tag := '   * Recommended for this PC';
    ModelList.AddCheckBox(VName[I] + Tag, IntToStr(VMB[I]) + ' MB', 0, I = RecIdx, True, False, True, nil);
  end;
  ModelList.AddGroup('Run speech recognition on', '', 0, nil);
  ModelList.AddRadioButton('Automatic - graphics card when usable, otherwise the processor', '', 1, True, True, nil);
  ModelList.AddRadioButton('Processor only (smaller download, works on every PC)', '', 1, False, True, nil);
  ModelList.OnClickCheck := @UpdateTotal;
  T := ModelList.Top + ModelList.Height + 8;
  L := MakeLabel(ModelPage, T, VDesc[0] + '  /  Plus: ' + VDesc[1] + '  /  Clean: ' + VDesc[2] + '  /  Pro: ' + VDesc[3], False);
  L.Font.Color := clGray;
  TotalLabel := MakeLabel(ModelPage, L.Top + L.Height + 8, '', True);

  { Writing assistant }
  AsstPage := CreateCustomPage(ModelPage.ID, 'Writing assistant',
    'Optional: a small AI that runs on this PC for the Email, Prompt, Story and other writing modes.');
  AsstCheck := TNewCheckBox.Create(AsstPage);
  AsstCheck.Parent := AsstPage.Surface;
  AsstCheck.Width := AsstPage.SurfaceWidth;
  AsstCheck.Caption := Format('Install the local writing assistant (about %.1f GB)', [(LlmMB + 200) / 1000.0]);
  AsstCheck.Checked := LlmOffice <> '';
  AsstCheck.Enabled := LlmOffice <> '';
  AsstCheck.OnClick := @UpdateTotal;
  if LlmOffice = '' then
    S := 'This PC has under 8 GB of memory, so the writing assistant is skipped. The writing modes still work using simple templates.'
  else if LlmOffice = LlmCreative then
    S := 'Model:  ' + LlmOffice + '  (Gemma 3 1B: small and fast on a processor)' + #13#10#13#10 +
         'Chosen for your ' + Format('%.0f GB', [RamGB]) + ' of memory. It runs on the processor, or a graphics card if there is one.' + #13#10#13#10 +
         'Every result also goes through a "make it sound human" step that removes AI-sounding phrases. ' +
         'Without the assistant, Dictate works fully and the writing modes fill in a simple template.'
  else
    S := 'Emails, replies, prompts and notes:  ' + LlmOffice + '  (best at following instructions)' + #13#10 +
         'Stories, posts and letters:  ' + LlmCreative + '  (most natural writing)' + #13#10#13#10 +
         'Chosen for your ' + Format('%.0f GB', [RamGB]) + ' of memory. They run on the processor, or a graphics card if there is one. ' +
         'You can switch models later in Settings.' + #13#10#13#10 +
         'Every result also goes through a "make it sound human" step that removes AI-sounding phrases.';
  MakeLabel(AsstPage, AsstCheck.Top + AsstCheck.Height + 12, S, False);

  UpdateTotal(nil);

  DownloadPage := CreateDownloadPage('Downloading', 'Downloading speech models and components...', nil);
  SetupPage := CreateOutputProgressPage('Setting up', 'Getting the speech engine ready. This can take a few minutes.');
end;

procedure InitializeWizard;
begin
  InitVariants;
  DetectHardware;
  CreatePages;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var I: Integer; Any: Boolean;
begin
  Result := True;
  if CurPageID = ModelPage.ID then
  begin
    Any := False;
    for I := 0 to NV - 1 do if ModelList.Checked[I] then Any := True;
    if not Any then
    begin
      MsgBox('Please choose at least one speech model.', mbInformation, MB_OK);
      Result := False;
    end;
  end;
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo, MemoComponentsInfo,
  MemoGroupInfo, MemoTasksInfo: String): String;
var I: Integer; S: String;
begin
  S := MemoDirInfo + NewLine + NewLine + 'Speech models:' + NewLine;
  for I := 0 to NV - 1 do if ModelList.Checked[I] then S := S + Space + VName[I] + NewLine;
  S := S + NewLine + 'Runs on:' + NewLine;
  if UseCpuOnly or not HasCuda then S := S + Space + 'Processor (CPU)' + NewLine
  else S := S + Space + 'NVIDIA graphics card, with the processor as backup' + NewLine;
  S := S + NewLine + 'Writing assistant:' + NewLine;
  if AsstCheck.Checked and (LlmOffice = LlmCreative) then S := S + Space + LlmOffice + NewLine
  else if AsstCheck.Checked then S := S + Space + LlmOffice + ' (office writing), ' + LlmCreative + ' (creative writing)' + NewLine
  else S := S + Space + 'Not installed (templates)' + NewLine;
  if MemoTasksInfo <> '' then S := S + NewLine + MemoTasksInfo;
  Result := S + NewLine + NewLine + TotalLabel.Caption;
end;

{ ---------------------------------------------------------------- downloads }
procedure AddModelFiles(I: Integer; const Repo: String; Names: TStringList);
var Base: String; K: Integer;
begin
  Base := '{#HF}' + Repo + '/resolve/main/';
  Names.Clear;
  if I = 3 then
  begin
    Names.Add('model.safetensors'); Names.Add('config.json'); Names.Add('generation_config.json');
    Names.Add('processor_config.json'); Names.Add('tokenizer.json'); Names.Add('tokenizer_config.json');
  end else begin
    Names.Add('model.bark'); Names.Add('bark_loader.py');
  end;
  Names.Add('NOTICE');
  DownloadPage.Clear;
  for K := 0 to Names.Count - 1 do
    DownloadPage.Add(Base + Names[K], VKey[I] + '_' + Names[K], '');
end;

function MoveIntoPlace(I: Integer; Names: TStringList; const Dest: String): Boolean;
var K: Integer; Src, Dst: String;
begin
  Result := True;
  for K := 0 to Names.Count - 1 do
  begin
    Src := ExpandConstant('{tmp}\') + VKey[I] + '_' + Names[K];
    Dst := Dest + '\' + Names[K];
    DeleteFile(Dst);
    if not RenameFile(Src, Dst) then
      if not FileCopy(Src, Dst, False) then Result := False;
  end;
end;

function DownloadModel(I: Integer): Boolean;
var Dest: String; Names: TStringList;
begin
  Result := False;
  Dest := ExpandConstant('{localappdata}\{#AppName}\models\') + VKey[I];
  ForceDirectories(Dest);
  Names := TStringList.Create;
  try
    { Try the main repo, then the alternative name }
    AddModelFiles(I, VRepo1[I], Names);
    try
      DownloadPage.Download;
      Result := True;
    except
      AddModelFiles(I, VRepo2[I], Names);
      try
        DownloadPage.Download;
        Result := True;
      except
        Result := False;
      end;
    end;
    if Result then Result := MoveIntoPlace(I, Names, Dest);
  finally
    Names.Free;
  end;
end;

procedure RunDownloads;
var I: Integer; Err: Integer;
begin
  DownloadPage.Show;
  try
    for I := 0 to NV - 1 do
      if ModelList.Checked[I] then
      begin
        DownloadPage.SetText('Downloading ' + VName[I] + ' (' + IntToStr(VMB[I]) + ' MB)', '');
        if not DownloadModel(I) then AddFail(VName[I] + ' did not download');
      end;

    if AsstCheck.Checked and not FileExists(ExpandConstant('{localappdata}\Programs\Ollama\ollama.exe')) then
    begin
      DownloadPage.Clear;
      DownloadPage.Add('https://ollama.com/download/OllamaSetup.exe', 'OllamaSetup.exe', '');
      try
        DownloadPage.SetText('Downloading the writing assistant runtime (Ollama)', '');
        DownloadPage.Download;
        DownloadPage.SetText('Installing the writing assistant runtime...', '');
        if not Exec(ExpandConstant('{tmp}\OllamaSetup.exe'), '/VERYSILENT /NORESTART /SUPPRESSMSGBOXES', '',
                    SW_HIDE, ewWaitUntilTerminated, Err) or (Err <> 0) then
          AddFail('Writing assistant runtime (Ollama) did not install');
      except
        AddFail('Writing assistant runtime (Ollama) did not download');
      end;
    end;
  finally
    DownloadPage.Hide;
  end;
end;

{ ---------------------------------------------------------------- engine setup }
procedure RunEngineSetup;
var Line, DoneA: AnsiString; Params, StatusFile, DoneFile, Done, Models, Dev: String; Err, P, Pct, Waited, I: Integer;
begin
  StatusFile := ExpandConstant('{tmp}\setup-status.txt');
  DoneFile := ExpandConstant('{tmp}\setup-done.txt');
  DeleteFile(StatusFile); DeleteFile(DoneFile);
  Models := '';
  for I := 0 to NV - 1 do if ModelList.Checked[I] then Models := Models + VKey[I] + ',';
  if UseCpuOnly then Dev := 'cpu' else Dev := 'auto';
  Params := '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + ExpandConstant('{app}\bootstrap.ps1') + '"' +
            ' -AppDir "' + ExpandConstant('{app}') + '" -Edition {#Profile} -Models "' + Models + '" -Device ' + Dev +
            ' -StatusFile "' + StatusFile + '" -DoneFile "' + DoneFile + '"';
  if AsstCheck.Checked then Params := Params + ' -Assistant -LlmModel "' + LlmOffice + ',' + LlmCreative + '"';

  SetupPage.Show;
  try
    SetupPage.SetText('Starting...', '');
    SetupPage.SetProgress(0, 100);
    if not ShellExec('', 'powershell.exe', Params, ExpandConstant('{app}'), SW_HIDE, ewNoWait, Err) then
    begin
      AddFail('Could not start the engine setup (PowerShell)');
      Exit;
    end;
    Waited := 0;
    while not FileExists(DoneFile) do
    begin
      if LoadStringFromFile(StatusFile, Line) then
      begin
        P := Pos('|', String(Line));
        if P > 0 then
        begin
          Pct := StrToIntDef(Copy(String(Line), 1, P - 1), 0);
          SetupPage.SetText(Trim(Copy(String(Line), P + 1, Length(Line))), 'You can keep using your computer while this runs.');
          SetupPage.SetProgress(Pct, 100);
        end;
      end else
        SetupPage.SetProgress(SetupPage.ProgressBar.Position, 100);
      Sleep(250);
      Waited := Waited + 250;
      if Waited > 3 * 60 * 60 * 1000 then begin AddFail('Engine setup timed out'); Exit; end;
    end;
    DoneA := '';
    LoadStringFromFile(DoneFile, DoneA);
    Done := Trim(String(DoneA));
    if Copy(Done, 1, 2) = 'ok' then EngineOK := True
    else begin
      if Copy(Done, 1, 5) = 'fail|' then Done := Copy(Done, 6, Length(Done));
      StringChangeEx(Done, ';', #13#10 + '  - ', True);
      AddFail(Done);
      EngineOK := FileExists(ExpandConstant('{app}\env\Scripts\pythonw.exe'));
    end;
    SetupPage.SetProgress(100, 100);
  finally
    SetupPage.Hide;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    RunDownloads;
    RunEngineSetup;
  end;
end;

function EngineReady: Boolean;
begin
  Result := EngineOK;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpFinished) and (Failures <> '') then
    WizardForm.FinishedLabel.Caption :=
      '{#AppName} is installed, but some parts need another try:' + #13#10 + Failures + #13#10#13#10 +
      'Open {#AppName} and go to Settings > Models to retry. Details are in ' +
      ExpandConstant('{localappdata}\{#AppName}\setup.log') + '.';
end;
