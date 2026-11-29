$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

function Find-WiaProperty($Properties, [int]$Id) {
    foreach ($Property in $Properties) {
        if ($Property.PropertyID -eq $Id) { return $Property }
    }
}

function Get-RequiredProperty($Properties, [int]$Id, [string]$Setting) {
    $Property = Find-WiaProperty $Properties $Id
    if ($null -eq $Property) { throw "The WIA driver does not expose the $Setting setting." }
    return $Property
}

function Assert-Supported($Property, [int]$Dpi) {
    if ($Property.SubType -eq 2) {  # ListSubType
        $Supported = @($Property.SubTypeValues | ForEach-Object { [int]$_ })
        if ($Supported -notcontains $Dpi) {
            throw "The scanner does not support $Dpi DPI. Supported: $($Supported -join ', ') DPI."
        }
    } elseif ($Property.SubType -eq 1) {  # RangeSubType
        if ($Dpi -lt $Property.SubTypeMin -or $Dpi -gt $Property.SubTypeMax) {
            throw "The scanner does not support $Dpi DPI. Supported: $($Property.SubTypeMin)-$($Property.SubTypeMax) DPI."
        }
    }
}

function Get-Flatbed($Device) {
    $LegacyItem = $null
    foreach ($Item in $Device.Items) {
        $Category = Find-WiaProperty $Item.Properties 4125  # WIA_IPA_ITEM_CATEGORY
        if ($null -ne $Category) {
            if ([guid]$Category.Value -eq [guid]'fb607b1f-43f3-488b-855b-fb703ec342a6') {
                return $Item  # WIA_CATEGORY_FLATBED
            }
        } elseif ($null -eq $LegacyItem) {
            $LegacyItem = $Item
        }
    }

    # WIA 1 drivers can expose one item and select the source on the device.
    $Capabilities = Find-WiaProperty $Device.Properties 3086
    if ($null -eq $LegacyItem -or ($null -ne $Capabilities -and -not ($Capabilities.Value -band 2))) {
        throw 'The selected scanner does not expose a WIA flatbed.'
    }
    $Source = Find-WiaProperty $Device.Properties 3088  # WIA_DPS_DOCUMENT_HANDLING_SELECT
    if ($null -ne $Source) {
        if (-not $Source.IsReadOnly) { $Source.Value = 2 }  # FLATBED
        elseif (-not ($Source.Value -band 2)) { throw 'The WIA driver cannot select the flatbed.' }
    }
    return $LegacyItem
}

function Read-Flatbed($Device, [int]$Dpi, [string]$OutputPath) {
    $Item = Get-Flatbed $Device
    $Properties = $Item.Properties
    $Intent = Find-WiaProperty $Properties 6146  # WIA_IPS_CUR_INTENT
    if ($null -ne $Intent -and -not $Intent.IsReadOnly) { $Intent.Value = 1 }  # Color

    # Set resolution and origin before querying the maximum extent in pixels.
    foreach ($Id in 6147, 6148) {
        $Resolution = Get-RequiredProperty $Properties $Id 'resolution'
        Assert-Supported $Resolution $Dpi
        $Resolution.Value = $Dpi
    }
    foreach ($Id in 6149, 6150) { (Get-RequiredProperty $Properties $Id 'scan origin').Value = 0 }
    foreach ($Id in 6151, 6152) {
        $Extent = Get-RequiredProperty $Properties $Id 'scan area'
        $Extent.Value = [int]$Extent.SubTypeMax
    }

    $Image = $Item.Transfer('{B96B3CAB-0728-11D3-9D7B-0000F81EF32E}')  # BMP
    $Image.SaveFile($OutputPath)
}

try {
    $Manager = New-Object -ComObject WIA.DeviceManager
    if ($env:PHOTOSCAN_WIA_ACTION -eq 'list') {
        $Scanners = @(foreach ($Info in $Manager.DeviceInfos) {
            if ($Info.Type -eq 1) {  # ScannerDeviceType
                $Id = $Info.DeviceID
                $Name = (Find-WiaProperty $Info.Properties 7).Value  # WIA_DIP_DEV_NAME
                @{ id = $Id; name = if ($Name) { $Name } else { $Id } }
            }
        })
        [Console]::WriteLine((ConvertTo-Json -InputObject $Scanners -Compress))
    } else {
        foreach ($Info in $Manager.DeviceInfos) {
            if ($Info.Type -eq 1 -and $Info.DeviceID -eq $env:PHOTOSCAN_WIA_DEVICE) {
                Read-Flatbed ($Info.Connect()) $env:PHOTOSCAN_WIA_DPI $env:PHOTOSCAN_WIA_OUTPUT
                return
            }
        }
        throw 'The selected WIA scanner is unavailable. Reconnect it and restart the app.'
    }
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
