<#
.SYNOPSIS
  Clones all verified GitHub skill/video repos from the user's reference images
  into .\vendor\ and installs their SKILL.md folders into .\.agents\skills\
  for Antigravity workspace discovery (no API keys required).
#>

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
$Vendor = Join-Path $Root "vendor"
$SkillsDest = Join-Path $Root ".agents\skills"

New-Item -ItemType Directory -Force -Path $Vendor | Out-Null
New-Item -ItemType Directory -Force -Path $SkillsDest | Out-Null

$Repos = @(
  @{ Name = "instagram-agent-skill"; Url = "https://github.com/Jakeschincariol/instagram-agent-skill.git"; Kind = "skill" },
  @{ Name = "yt-dlp"; Url = "https://github.com/yt-dlp/yt-dlp.git"; Kind = "tool" },
  @{ Name = "whisper"; Url = "https://github.com/openai/whisper.git"; Kind = "tool" },
  @{ Name = "ffmpeg-skill"; Url = "https://github.com/kajisho5/ffmpeg-skill.git"; Kind = "skill" },
  @{ Name = "claude-ffmpeg-skill"; Url = "https://github.com/ychoi-kr/claude-ffmpeg-skill.git"; Kind = "skill" },
  @{ Name = "ghost-editor"; Url = "https://github.com/kurbaitaev/ghost-editor.git"; Kind = "skill" },
  @{ Name = "claude-shorts"; Url = "https://github.com/AgriciDaniel/claude-shorts.git"; Kind = "skill" },
  @{ Name = "threejs-skills-cloudai"; Url = "https://github.com/CloudAI-X/threejs-skills.git"; Kind = "skill" },
  @{ Name = "threejs-skills-alt"; Url = "https://github.com/full-stack-skills/threejs-skills.git"; Kind = "skill" },
  @{ Name = "motion-skills-iart"; Url = "https://github.com/iart-ai/motion-skills.git"; Kind = "skill" },
  @{ Name = "motion-graphics-barty"; Url = "https://github.com/Barty-Bart/motion-graphics.git"; Kind = "skill" },
  @{ Name = "motion-graphics-matty"; Url = "https://github.com/mattypark/Motion-graphics-skill.git"; Kind = "skill" },
  @{ Name = "MotionClone-LPengYang"; Url = "https://github.com/LPengYang/MotionClone.git"; Kind = "research" },
  @{ Name = "hyperframes"; Url = "https://github.com/heygen-com/hyperframes.git"; Kind = "skill" },
  @{ Name = "awesome-claude-video-skills"; Url = "https://github.com/zhuyansen/awesome-claude-video-skills.git"; Kind = "directory" }
)

$Results = @()
foreach ($r in $Repos) {
  $dest = Join-Path $Vendor $r.Name
  if (Test-Path (Join-Path $dest ".git")) {
    Write-Host "[skip] Already cloned: $($r.Name)"
    $Results += [pscustomobject]@{ Name = $r.Name; Status = "already_cloned"; Url = $r.Url }
    continue
  }
  Write-Host "[clone] $($r.Name) <- $($r.Url)"
  $env:GIT_TERMINAL_PROMPT = "0"
  if ($r.Name -eq "hyperframes") {
    git clone --depth 1 --filter=blob:none --no-checkout --single-branch $r.Url $dest 2>&1 | Out-Null
    if ($LASTEXITCODE -eq 0 -and (Test-Path $dest)) {
      git -C $dest sparse-checkout init --cone 2>&1 | Out-Null
      git -C $dest sparse-checkout set skills packages 2>&1 | Out-Null
      git -C $dest checkout 2>&1 | Out-Null
    }
  } else {
    git clone --depth 1 --single-branch $r.Url $dest 2>&1 | Out-Null
  }
  if ($LASTEXITCODE -eq 0 -and (Test-Path $dest)) {
    $Results += [pscustomobject]@{ Name = $r.Name; Status = "cloned"; Url = $r.Url }
  } else {
    Write-Host "[warn] Failed to clone $($r.Name) ($($r.Url))"
    if (Test-Path $dest) { Remove-Item -Recurse -Force $dest -ErrorAction SilentlyContinue }
    $Results += [pscustomobject]@{ Name = $r.Name; Status = "failed"; Url = $r.Url }
  }
}

# Discover every SKILL.md inside cloned skill repos and register into .agents\skills\
$InstalledSkills = @()
foreach ($r in $Repos | Where-Object { $_.Kind -eq "skill" }) {
  $repoPath = Join-Path $Vendor $r.Name
  if (-not (Test-Path $repoPath)) { continue }
  $skillFiles = Get-ChildItem -Path $repoPath -Filter "SKILL.md" -Recurse -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -notmatch "\\node_modules\\|\\\.git\\|\\\.venv\\" }
  foreach ($sf in $skillFiles) {
    $srcDir = $sf.Directory
    $skillName = $srcDir.Name
    if ($skillName -eq $r.Name -or $skillName -eq "skill" -or $skillName -eq "skills") {
      $skillName = $r.Name
    }
    $targetDir = Join-Path $SkillsDest $skillName
    if (Test-Path $targetDir) {
      $skillName = "$($r.Name)--$($srcDir.Name)"
      $targetDir = Join-Path $SkillsDest $skillName
    }
    New-Item -ItemType Directory -Force -Path $targetDir | Out-Null
    Get-ChildItem -Path $srcDir.FullName -Force | Where-Object { $_.Name -notin @(".git", "node_modules", ".venv", "__pycache__") } | ForEach-Object {
      Copy-Item -Path $_.FullName -Destination (Join-Path $targetDir $_.Name) -Recurse -Force
    }
    $InstalledSkills += [pscustomobject]@{ Skill = $skillName; SourceRepo = $r.Name; Path = ".agents/skills/$skillName/SKILL.md" }
  }
}

Write-Host "`n=== CLONE SUMMARY ==="
$Results | Format-Table -AutoSize
Write-Host "=== INSTALLED ANTIGRAVITY SKILLS ($($InstalledSkills.Count)) ==="
$InstalledSkills | Sort-Object SourceRepo, Skill | Format-Table -AutoSize

$Manifest = @{
  updated_at = (Get-Date).ToUniversalTime().ToString("o")
  repos = $Results
  skills = $InstalledSkills
}
$Manifest | ConvertTo-Json -Depth 4 | Set-Content -Path (Join-Path $Root "config\installed_skills.json") -Encoding UTF8
