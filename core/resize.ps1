param(
    [Parameter(Mandatory=$true)][string]$In,
    [Parameter(Mandatory=$true)][string]$Out,
    [Parameter(Mandatory=$true)][double]$Scale
)
# High-quality upscale using built-in WIC/WPF (PresentationCore).
# TransformedBitmap uses Fant resampling; then flatten onto an opaque white
# background and drop alpha, so the OMR engine never sees a black page.
Add-Type -AssemblyName PresentationCore
$uri = New-Object System.Uri((Resolve-Path $In).Path)
$frame = [System.Windows.Media.Imaging.BitmapFrame]::Create($uri)
$transform = New-Object System.Windows.Media.ScaleTransform($Scale, $Scale)
$scaled = New-Object System.Windows.Media.Imaging.TransformedBitmap($frame, $transform)

$w = $scaled.PixelWidth
$h = $scaled.PixelHeight
$visual = New-Object System.Windows.Media.DrawingVisual
$dc = $visual.RenderOpen()
$white = [System.Windows.Media.Brushes]::White
$dc.DrawRectangle($white, $null, (New-Object System.Windows.Rect(0, 0, $w, $h)))
$dc.DrawImage($scaled, (New-Object System.Windows.Rect(0, 0, $w, $h)))
$dc.Close()

$rtb = New-Object System.Windows.Media.Imaging.RenderTargetBitmap($w, $h, 96, 96, [System.Windows.Media.PixelFormats]::Pbgra32)
$rtb.Render($visual)
$rgb = New-Object System.Windows.Media.Imaging.FormatConvertedBitmap($rtb, [System.Windows.Media.PixelFormats]::Rgb24, $null, 0)

$enc = New-Object System.Windows.Media.Imaging.PngBitmapEncoder
$enc.Frames.Add([System.Windows.Media.Imaging.BitmapFrame]::Create($rgb))
$fs = [System.IO.File]::Open($Out, [System.IO.FileMode]::Create)
$enc.Save($fs)
$fs.Close()
