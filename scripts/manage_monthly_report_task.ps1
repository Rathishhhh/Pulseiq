param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('Register', 'Inspect', 'Run', 'Disable', 'Unregister')]
    [string]$Mode,
    [string]$TaskName = 'PulseIQ-Monthly-Management-Report',
    [string]$At = '08:00',
    [string]$ProjectRoot
)

$ErrorActionPreference = 'Stop'
if ([string]::IsNullOrWhiteSpace($ProjectRoot)) {
    $ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
}
$ProjectRoot = (Resolve-Path -LiteralPath $ProjectRoot).Path
$Runner = Join-Path $ProjectRoot 'scripts\run_previous_month_report.ps1'
if (-not (Test-Path -LiteralPath $Runner -PathType Leaf)) {
    throw "Monthly report runner is missing: $Runner"
}

switch ($Mode) {
    'Register' {
        $parsedAt = [datetime]::MinValue
        if (-not [datetime]::TryParseExact($At, 'HH:mm', [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::None, [ref]$parsedAt)) {
            throw "At must be a 24-hour time in HH:mm format; received '$At'."
        }

        # Task Scheduler's XML schema supports monthly calendar triggers even on
        # systems whose ScheduledTasks cmdlets do not expose -Monthly.
        $startBoundary = '{0}T{1}:00' -f (Get-Date -Format 'yyyy-MM-dd'), $parsedAt.ToString('HH:mm')
        $description = 'Builds the previous month PulseIQ workbook and logs the result.'
        $arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$Runner`" -ProjectRoot `"$ProjectRoot`""
        $escapedStartBoundary = [System.Security.SecurityElement]::Escape($startBoundary)
        $escapedDescription = [System.Security.SecurityElement]::Escape($description)
        $escapedRunner = [System.Security.SecurityElement]::Escape($Runner)
        $escapedArguments = [System.Security.SecurityElement]::Escape($arguments)
        $escapedProjectRoot = [System.Security.SecurityElement]::Escape($ProjectRoot)
        $userId = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
        $escapedUserId = [System.Security.SecurityElement]::Escape($userId)
        $taskXml = @"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>$escapedDescription</Description></RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>$escapedStartBoundary</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByMonth><DaysOfMonth><Day>1</Day></DaysOfMonth><Months>
        <January/><February/><March/><April/><May/><June/><July/><August/><September/><October/><November/><December/>
      </Months></ScheduleByMonth>
    </CalendarTrigger>
  </Triggers>
  <Principals><Principal id="Author"><UserId>$escapedUserId</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>true</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>true</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT2H</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author"><Exec><Command>powershell.exe</Command><Arguments>$escapedArguments</Arguments><WorkingDirectory>$escapedProjectRoot</WorkingDirectory></Exec></Actions>
</Task>
"@
        Register-ScheduledTask -TaskName $TaskName -Xml $taskXml -Force | Out-Null
        Write-Output "Registered '$TaskName' for day 1 of each month at $At (local time)."
    }
    'Inspect' {
        Get-ScheduledTask -TaskName $TaskName | Select-Object TaskName, State, TaskPath
        Get-ScheduledTaskInfo -TaskName $TaskName | Select-Object LastRunTime, LastTaskResult, NextRunTime
    }
    'Run' {
        Start-ScheduledTask -TaskName $TaskName
        Write-Output "Started '$TaskName'. Inspect its result with -Mode Inspect and read data\logs\monthly_reports."
    }
    'Disable' { Disable-ScheduledTask -TaskName $TaskName | Out-Null; Write-Output "Disabled '$TaskName'." }
    'Unregister' { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false; Write-Output "Removed '$TaskName'." }
}
