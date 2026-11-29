function New-Property([int]$Id, $Value, [int]$Maximum = 0, [int]$SubType = 0, $Values = @()) {
    [pscustomobject]@{
        PropertyID = $Id; Value = $Value; SubType = $SubType; SubTypeMax = $Maximum
        SubTypeValues = $Values; IsReadOnly = $false
    }
}

function New-FlatbedItem([bool]$Legacy) {
    $Properties = @(
        (New-Property 6146 2),
        (New-Property 6147 150 0 2 @(150, 300, 600)), (New-Property 6148 150 0 2 @(150, 300, 600)),
        (New-Property 6149 10), (New-Property 6150 10), (New-Property 6151 20 5000),
        (New-Property 6152 20 7000)
    )
    if (-not $Legacy) {
        $Properties += New-Property 4125 '{FB607B1F-43F3-488B-855B-FB703EC342A6}'
    }
    if ($env:PHOTOSCAN_TEST_MISSING_EXTENT -eq '1') {
        $Properties = @($Properties | Where-Object PropertyID -ne 6152)
    }
    $Item = [pscustomobject]@{ Properties = $Properties; Legacy = $Legacy }
    $Item | Add-Member ScriptMethod Transfer {
        param($Format)
        if ($Format -ne '{B96B3CAB-0728-11D3-9D7B-0000F81EF32E}') { throw 'Expected BMP.' }
        if (($this.Properties | Select-Object -First 7).Value -join ',' -ne '1,600,600,0,0,5000,7000') {
            throw 'Unexpected color, resolution, or extent.'
        }
        if ($this.Legacy -and $LegacySource.Value -ne 2) { throw 'Expected legacy flatbed selection.' }
        $Image = [pscustomobject]@{}
        $Image | Add-Member ScriptMethod SaveFile {
            param($Path)
            [IO.File]::Copy($env:PHOTOSCAN_TEST_BMP, $Path)
        }
        return $Image
    }
    return $Item
}

function New-Device([string]$Id, [string]$Name, $Device) {
    $Info = [pscustomobject]@{ Type = 1; DeviceID = $Id; Properties = @(New-Property 7 $Name); Device = $Device }
    $Info | Add-Member ScriptMethod Connect { return $this.Device }
    return $Info
}

$Feeder = [pscustomobject]@{ Properties = @(New-Property 4125 '{FE131934-F84C-42AD-8DA4-6129CDDD7288}') }
$LegacySource = New-Property 3088 1
$WindowsScanner = New-Device 'flatbed {01}' ('{0}preuve' -f [char]0xC9) @{
    Items = @($Feeder, (New-FlatbedItem $false)); Properties = @()
}
$LegacyScanner = New-Device 'legacy {02}' 'Legacy scanner' @{
    Items = @(New-FlatbedItem $true); Properties = @((New-Property 3086 3), $LegacySource)
}

function New-Object([string]$ComObject) {
    if ($ComObject -ne 'WIA.DeviceManager') { throw 'Unexpected COM object.' }
    $Devices = if ($env:PHOTOSCAN_TEST_NO_SCANNERS -ne '1') {
        @([pscustomobject]@{Type = 2; DeviceID = 'camera'}, $WindowsScanner, $LegacyScanner)
    }
    return [pscustomobject]@{ DeviceInfos = $Devices }
}
