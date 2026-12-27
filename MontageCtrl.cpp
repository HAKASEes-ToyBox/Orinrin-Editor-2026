/*! @file
	@brief ＡＡモンタージュ（パーツ庫検索・サイズ同期・両目分離配置）の管理
	このファイルは MontageCtrl.cpp です。
	@date	2026/12/16
*/

/*
Orinrin Editor : AsciiArt Story Editor for Japanese Only
Copyright (C) 2011 - 2013 Orinrin/SikigamiHNQ

This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version.
This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
See the GNU General Public License for more details.
You should have received a copy of the GNU General Public License along with this program.
If not, see <http://www.gnu.org/licenses/>.
*/
//-------------------------------------------------------------------------------------------------

#include "stdafx.h"
#include "OrinrinEditor.h"
//-------------------------------------------------------------------------------------------------

#define MONTAGECTRL_CLASS	TEXT("MONTAGECTRL_CLASS")
#define MONTAGELIST_CLASS	TEXT("MONTAGELIST_CLASS")
#define MONTAGEVIEW_CLASS	TEXT("MONTAGEVIEW_CLASS")
#define MONTAGEREG_CLASS	TEXT("MONTAGEREG_CLASS")
#define MONTAGETEXT_CLASS	TEXT("MONTAGETEXT_CLASS")

//	カテゴリＩＤ
#define MTG_CAT_ALL			0
#define MTG_CAT_FACE		1
#define MTG_CAT_EYES		2
#define MTG_CAT_MOUTH		3
#define MTG_CAT_NOSE		4
#define MTG_CAT_HAIR		5
#define MTG_CAT_BODY		6
#define MTG_CAT_OTHER		7
#define MTG_CAT_MANPU		8
#define MTG_CAT_FUKIDASHI	9
#define MTG_CAT_MAX			9

//	顔の向きＩＤ
#define MTG_DIR_ALL			0
#define MTG_DIR_FRONT		1
#define MTG_DIR_LEFT		2
#define MTG_DIR_RIGHT		3
#define MTG_DIR_BACK		4

//	両目調整ターゲット
#define MTG_EYE_BOTH		0
#define MTG_EYE_LEFT		1
#define MTG_EYE_RIGHT		2

//	コントロールＩＤ
#define IDC_MTG_INFO		4001
#define IDC_MTG_CAT			4002
#define IDC_MTG_DIR			4003
#define IDC_MTG_REG			4004
#define IDC_MTG_RELOAD		4005
#define IDC_MTG_SYNC		4006
#define IDC_MTG_STRICT		4007
#define IDC_MTG_LIST		4008
#define IDC_MTG_EYE_BOTH	4009
#define IDC_MTG_EYE_L		4010
#define IDC_MTG_EYE_R		4011
#define IDC_MTG_NARROW		4012
#define IDC_MTG_WIDEN		4013
#define IDC_MTG_TRANS		4014
#define IDC_MTG_OVERWRITE	4015
#define IDC_MTG_INSERT		4016
#define IDC_MTG_CANCEL		4017
#define IDC_MTG_HINT		4018
#define IDC_MTG_TAB			4019

//	登録小窓用コントロールＩＤ
#define IDC_MREG_NAME		4101
#define IDC_MREG_CAT		4102
#define IDC_MREG_DIR		4103
#define IDC_MREG_OK			4104
#define IDC_MREG_CANCEL		4105

//	空間テキスト入力窓用コントロールＩＤ
#define IDC_FTXT_OVER		4201
#define IDC_FTXT_INS		4202
#define IDC_FTXT_TRANS		4203
#define IDC_FTXT_CLOSE		4204
#define IDC_FTXT_EDIT		4205
#define FTXT_BAR_H			26
#define FTXT_PAD			2

#define MTG_VIEW_MARGIN		4
#define MTG_CARD_H			118
#define MTG_THUMB_W			116
#define MTG_THUMB_H			76

typedef struct tagMONTAGE_PART
{
	wstring	wsName;
	wstring	wsAA;
	INT		iCategory;
	INT		iDirection;
	INT		iDotW;
	INT		iLineH;

	BOOLEAN	bIsEyePair;
	wstring	wsLeftAA;
	wstring	wsRightAA;
	INT		iLeftW;
	INT		iLeftH;
	INT		iLeftOffX;
	INT		iLeftOffY;
	INT		iRightW;
	INT		iRightH;
	INT		iRightOffX;
	INT		iRightOffY;

	HBITMAP	hThumbBmp;

} MONTAGE_PART, *LPMONTAGE_PART;
//-------------------------------------------------------------------------------------------------

extern HWND			ghPrntWnd;
extern HWND			ghViewWnd;
extern HFONT		ghAaFont;
extern BYTE			gbAlpha;
extern BOOLEAN		gbExtract;
extern UINT			gbSqSelect;
extern INT			gdDocXdot;
extern INT			gdDocLine;
extern INT			gdHideXdot;
extern INT			gdViewTopLine;
//-------------------------------------------------------------------------------------------------

static HINSTANCE	ghMtgInst = NULL;
static TCHAR		gatPartsDir[MAX_PATH];

static ATOM			gMtgCtrlAtom = 0;
static ATOM			gMtgListAtom = 0;
static ATOM			gMtgViewAtom = 0;
static ATOM			gMtgRegAtom  = 0;
static ATOM			gMtgTextAtom = 0;

static HWND			ghMontageWnd     = NULL;
static HWND			ghMontageTabWnd  = NULL;
static HWND			ghMontageListWnd = NULL;
static HWND			ghMontageViewWnd = NULL;
static HWND			ghFreeTextWnd    = NULL;
static HWND			ghFreeEditWnd    = NULL;
static WNDPROC		gpfOrigFreeEdit  = NULL;
static HFONT		ghUiFont         = NULL;

static sqlite3*		gpMontageDb = NULL;
static vector<MONTAGE_PART>	gvcAllParts;
static vector<INT>			gvcFilteredIdx;

//	状態管理
static INT		giCurPartIdx   = -1;
static INT		giEyeTarget    = MTG_EYE_BOTH;
static BOOLEAN	gbSyncSize     = TRUE;
static BOOLEAN	gbStrictSize   = FALSE;
static BOOLEAN	gbTransparent  = TRUE;

//	エディタ選択矩形同期キャッシュ
static BOOLEAN	gbHasSelRect   = FALSE;
static INT		gSelX          = 0;
static INT		gSelY          = 0;
static INT		gSelW          = 0;
static INT		gSelH          = 0;

//	配置プレビュー座標（ドキュメント単位）
static INT		gCurX   = 0, gCurY   = 0;
static INT		gLeftX  = 0, gLeftY  = 0;
static INT		gRightX = 0, gRightY = 0;

//	リストUIスクロール状態
static INT		giScrollPos    = 0;
static INT		giCols         = 3;

//	プレビュードラッグ状態
static BOOLEAN	gbPreviewDrag  = FALSE;
static POINT	gstDragStart   = { 0, 0 };
static INT		giDragOrigCX   = 0, giDragOrigCY = 0;
static INT		giDragOrigLX   = 0, giDragOrigLY = 0;
static INT		giDragOrigRX   = 0, giDragOrigRY = 0;

//	登録モーダル小窓用
typedef struct tagMREG_CTX
{
	BOOLEAN	bDone;
	BOOLEAN	bAccepted;
	TCHAR	atName[MAX_STRING];
	INT		iCat;
	INT		iDir;
} MREG_CTX;

//	空間選択モード状態
static BOOLEAN	gbFreeDragging    = FALSE;
static BOOLEAN	gbFreeRectActive  = FALSE;
static INT		gFreeStartX       = 0, gFreeStartY = 0;
static INT		gFreeEndX         = 0, gFreeEndY   = 0;
static INT		gFreeRectX        = 0, gFreeRectY  = 0;
static INT		gFreeRectW        = 0, gFreeRectH  = 0;
static BOOLEAN	gbMtgHiddenByMin      = FALSE;
static BOOLEAN	gbFreeTextHiddenByMin = FALSE;

//	空間テキスト入力レイヤボックス状態
static INT		gTextDocX         = 0, gTextDocY   = 0;
static BOOLEAN	gbTextTrans       = TRUE;
static BOOLEAN	gbTextDrag        = FALSE;
static POINT	gstTextDragStart  = { 0, 0 };
static INT		giTextDragOrigX   = 0, giTextDragOrigY = 0;
//-------------------------------------------------------------------------------------------------

static LRESULT CALLBACK MontageCtrlProc( HWND, UINT, WPARAM, LPARAM );
static LRESULT CALLBACK MontageListProc( HWND, UINT, WPARAM, LPARAM );
static LRESULT CALLBACK MontageViewProc( HWND, UINT, WPARAM, LPARAM );
static LRESULT CALLBACK MontageRegProc( HWND, UINT, WPARAM, LPARAM );
static LRESULT CALLBACK MontageTextProc( HWND, UINT, WPARAM, LPARAM );
static LRESULT CALLBACK MontageTextEditProc( HWND, UINT, WPARAM, LPARAM );
static VOID		MontageOpenTextLayer( INT, INT );
static VOID		MontageUpdateFreeTextPos( VOID );
static HRESULT	MontageApplyFreeText( BOOLEAN );

static VOID		MontageLayoutControls( HWND );
static VOID		MontageQueryParts( VOID );
static VOID		MontageLoadAllParts( VOID );
static VOID		MontageFreeAllParts( VOID );
static VOID		MontageStartPreview( INT );
static VOID		MontageClosePreview( VOID );
static VOID		MontageUpdatePreviewWindow( VOID );
static VOID		MontageUpdateControlsState( VOID );
static HRESULT	MontageApplyToEditor( BOOLEAN );
static VOID		MontageMovePreviewByDelta( INT, INT );
static VOID		MontageCycleEyeTarget( VOID );
static VOID		MontageAdjustEyeGap( INT );
//-------------------------------------------------------------------------------------------------

static CONST TCHAR* gatCatNames[] = {
	TEXT("すべて"), TEXT("顔"), TEXT("目"), TEXT("口"), TEXT("鼻"),
	TEXT("髪"), TEXT("服装＋肌"), TEXT("その他"), TEXT("漫符"), TEXT("吹き出し")
};
static CONST INT gTabToCat[] = {
	MTG_CAT_ALL, MTG_CAT_FACE, MTG_CAT_EYES, MTG_CAT_MOUTH, MTG_CAT_NOSE,
	MTG_CAT_HAIR, MTG_CAT_BODY, MTG_CAT_MANPU, MTG_CAT_FUKIDASHI, MTG_CAT_OTHER
};
#define MTG_TAB_COUNT		10
static CONST TCHAR* gatDirNames[] = {
	TEXT("すべて"), TEXT("正面"), TEXT("左向き"), TEXT("右向き"), TEXT("背面")
};
static CONST TCHAR* gatDirShort[] = {
	TEXT("-"), TEXT("正"), TEXT("左"), TEXT("右"), TEXT("背")
};
//-------------------------------------------------------------------------------------------------

static BOOLEAN IsMtgBlankChar( TCHAR ch )
{
	if( TEXT(' ') == ch || TEXT('　') == ch || TEXT('\t') == ch )	return TRUE;
	if( 0x2000 <= ch && ch <= 0x200B )	return TRUE;
	return FALSE;
}
//-------------------------------------------------------------------------------------------------

static wstring TrimWString( const wstring& src )
{
	size_t b = 0, e = src.size();
	while( b < e && (src[b] == TEXT(' ') || src[b] == TEXT('　') || src[b] == TEXT('\t')) )	b++;
	while( e > b && (src[e - 1] == TEXT(' ') || src[e - 1] == TEXT('　') || src[e - 1] == TEXT('\t')) )	e--;
	return src.substr( b, e - b );
}
//-------------------------------------------------------------------------------------------------

static vector<wstring> SplitAALines( const wstring& wsText )
{
	vector<wstring> out;
	wstring cur;
	for( size_t i = 0; i < wsText.size(); i++ )
	{
		TCHAR ch = wsText[i];
		if( ch == TEXT('\r') )
		{
			out.push_back( cur );
			cur.clear();
			if( i + 1 < wsText.size() && wsText[i + 1] == TEXT('\n') )	i++;
		}
		else if( ch == TEXT('\n') )
		{
			out.push_back( cur );
			cur.clear();
		}
		else
		{
			cur.push_back( ch );
		}
	}
	if( !cur.empty() || (!wsText.empty() && wsText.back() != TEXT('\n') && wsText.back() != TEXT('\r')) )
	{
		out.push_back( cur );
	}
	//	末尾の完全空行はトリム
	while( !out.empty() && out.back().empty() )
	{
		out.pop_back();
	}
	return out;
}
//-------------------------------------------------------------------------------------------------

/*!
	キャッシュHDCを使ってAA全体のドット幅と行数を高精度に計測する
*/
static VOID MontageMeasureAA( const wstring& wsAA, PINT pDotW, PINT pLineH )
{
	vector<wstring> lines = SplitAALines( wsAA );
	INT maxW = 0;
	GetHdcC();
	for( size_t r = 0; r < lines.size(); r++ )
	{
		INT lw = 0;
		for( size_t c = 0; c < lines[r].size(); c++ )
		{
			lw += ViewLetterWidthGetC( lines[r][c] );
		}
		if( lw > maxW )	maxW = lw;
	}
	ReleaseHdcC();

	if( pDotW )		*pDotW  = maxW;
	if( pLineH )	*pLineH = (INT)lines.size();
}
//-------------------------------------------------------------------------------------------------

/*!
	カテゴリ名文字列から定数ＩＤを判定する
*/
static INT ParseCategoryName( const wstring& wsCat, LPCTSTR ptFileName )
{
	if( wstring::npos != wsCat.find( TEXT("漫符") ) )	return MTG_CAT_MANPU;
	if( wstring::npos != wsCat.find( TEXT("吹き出し") ) || wstring::npos != wsCat.find( TEXT("フキダシ") ) )	return MTG_CAT_FUKIDASHI;
	if( wstring::npos != wsCat.find( TEXT("顔") ) || wstring::npos != wsCat.find( TEXT("輪郭") ) )	return MTG_CAT_FACE;
	if( wstring::npos != wsCat.find( TEXT("目") ) )	return MTG_CAT_EYES;
	if( wstring::npos != wsCat.find( TEXT("口") ) )	return MTG_CAT_MOUTH;
	if( wstring::npos != wsCat.find( TEXT("鼻") ) )	return MTG_CAT_NOSE;
	if( wstring::npos != wsCat.find( TEXT("髪") ) )	return MTG_CAT_HAIR;
	if( wstring::npos != wsCat.find( TEXT("服") ) || wstring::npos != wsCat.find( TEXT("肌") ) || wstring::npos != wsCat.find( TEXT("体") ) )
		return MTG_CAT_BODY;
	if( !wsCat.empty() )	return MTG_CAT_OTHER;

	if( ptFileName )
	{
		if( StrStrI( ptFileName, TEXT("manpu") )     || StrStr( ptFileName, TEXT("漫符") ) )	return MTG_CAT_MANPU;
		if( StrStrI( ptFileName, TEXT("fukidashi") ) || StrStr( ptFileName, TEXT("吹き出し") ) || StrStr( ptFileName, TEXT("フキダシ") ) )	return MTG_CAT_FUKIDASHI;
		if( StrStrI( ptFileName, TEXT("face") ) || StrStr( ptFileName, TEXT("顔") ) )	return MTG_CAT_FACE;
		if( StrStrI( ptFileName, TEXT("eye") )  || StrStr( ptFileName, TEXT("目") ) )	return MTG_CAT_EYES;
		if( StrStrI( ptFileName, TEXT("mouth") )|| StrStr( ptFileName, TEXT("口") ) )	return MTG_CAT_MOUTH;
		if( StrStrI( ptFileName, TEXT("nose") ) || StrStr( ptFileName, TEXT("鼻") ) )	return MTG_CAT_NOSE;
		if( StrStrI( ptFileName, TEXT("hair") ) || StrStr( ptFileName, TEXT("髪") ) )	return MTG_CAT_HAIR;
		if( StrStrI( ptFileName, TEXT("body") ) || StrStr( ptFileName, TEXT("服") ) || StrStr( ptFileName, TEXT("肌") ) )
			return MTG_CAT_BODY;
	}
	return MTG_CAT_OTHER;
}
//-------------------------------------------------------------------------------------------------

static INT ParseDirectionName( const wstring& wsDir )
{
	if( wstring::npos != wsDir.find( TEXT("左") ) )	return MTG_DIR_LEFT;
	if( wstring::npos != wsDir.find( TEXT("右") ) )	return MTG_DIR_RIGHT;
	if( wstring::npos != wsDir.find( TEXT("背") ) || wstring::npos != wsDir.find( TEXT("後") ) )
		return MTG_DIR_BACK;
	return MTG_DIR_FRONT;
}
//-------------------------------------------------------------------------------------------------

/*!
	ヘッダ [AA][タイトル|Cat:目|Dir:正面] から名前・カテゴリ・向きを抽出する
*/
static VOID ParsePartMetaHeader( const wstring& wsHeader, LPCTSTR ptFileName, MONTAGE_PART& part )
{
	wstring wsCat, wsDir;
	part.wsName.clear();

	size_t start = 0;
	BOOLEAN bFirst = TRUE;
	while( start <= wsHeader.size() )
	{
		size_t bar = wsHeader.find( TEXT('|'), start );
		wstring tok = (bar == wstring::npos) ? wsHeader.substr( start ) : wsHeader.substr( start, bar - start );
		tok = TrimWString( tok );

		if( bFirst )
		{
			part.wsName = tok;
			bFirst = FALSE;
		}
		else
		{
			if( 0 == tok.compare( 0, 4, TEXT("Cat:") ) || 0 == tok.compare( 0, 4, TEXT("cat:") ) )
			{
				wsCat = TrimWString( tok.substr( 4 ) );
			}
			else if( 0 == tok.compare( 0, 4, TEXT("Dir:") ) || 0 == tok.compare( 0, 4, TEXT("dir:") ) )
			{
				wsDir = TrimWString( tok.substr( 4 ) );
			}
		}
		if( bar == wstring::npos )	break;
		start = bar + 1;
	}

	if( part.wsName.empty() )	part.wsName = TEXT("無題パーツ");
	part.iCategory  = ParseCategoryName( wsCat, ptFileName );
	part.iDirection = ParseDirectionName( wsDir );
}
//-------------------------------------------------------------------------------------------------

/*!
	片側の文字リストから相対オフセット基準のAAテキストを構築する
*/
static VOID BuildSideEyeAA(
	const vector< vector< pair<INT, TCHAR> > >& sideRows,
	INT sideMinX, INT sideMaxX, INT sideMinY, INT sideMaxY,
	wstring& outAA, PINT pOutW, PINT pOutH )
{
	outAA.clear();
	if( sideMinY > sideMaxY || sideMaxX <= sideMinX )
	{
		if( pOutW )	*pOutW = 0;
		if( pOutH )	*pOutH = 0;
		return;
	}

	GetHdcC();
	for( INT r = sideMinY; r <= sideMaxY; r++ )
	{
		INT curX = 0;
		for( size_t i = 0; i < sideRows[r].size(); i++ )
		{
			INT chX = sideRows[r][i].first - sideMinX;
			TCHAR ch = sideRows[r][i].second;
			INT chW = ViewLetterWidthGetC( ch );
			INT gap = chX - curX;
			if( gap > 0 )
			{
				LPTSTR ptPad = DocPaddingSpaceMake( gap );
				if( ptPad )
				{
					outAA += ptPad;
					for( size_t k = 0; ptPad[k]; k++ )	curX += ViewLetterWidthGetC( ptPad[k] );
					FREE( ptPad );
				}
			}
			outAA.push_back( ch );
			curX += chW;
		}
		if( r < sideMaxY )	outAA += CH_CRLFW;
	}
	ReleaseHdcC();

	if( pOutW )	*pOutW = sideMaxX - sideMinX;
	if( pOutH )	*pOutH = (sideMaxY - sideMinY) + 1;
}
//-------------------------------------------------------------------------------------------------

/*!
	目パーツについて、全行貫通の中央空白ギャップを探して左右目自動分割を試みる
*/
static VOID MontageSplitEyes( MONTAGE_PART& part )
{
	part.bIsEyePair = FALSE;
	part.wsLeftAA.clear();
	part.wsRightAA.clear();
	part.iLeftW = part.iLeftH = part.iLeftOffX = part.iLeftOffY = 0;
	part.iRightW = part.iRightH = part.iRightOffX = part.iRightOffY = 0;

	if( MTG_CAT_EYES != part.iCategory || part.iDotW < 24 || part.iLineH <= 0 )	return;

	vector<wstring> lines = SplitAALines( part.wsAA );
	INT nLines = (INT)lines.size();
	if( nLines <= 0 )	return;

	vector<BYTE> occupied( (size_t)part.iDotW, 0 );
	vector< vector< pair<INT, TCHAR> > > charsPerRow( (size_t)nLines );

	GetHdcC();
	for( INT r = 0; r < nLines; r++ )
	{
		INT x = 0;
		for( size_t c = 0; c < lines[r].size(); c++ )
		{
			TCHAR ch = lines[r][c];
			INT w = ViewLetterWidthGetC( ch );
			if( !IsMtgBlankChar( ch ) )
			{
				charsPerRow[r].push_back( make_pair( x, ch ) );
				INT xEnd = x + w;
				if( xEnd > part.iDotW )	xEnd = part.iDotW;
				for( INT p = (x < 0 ? 0 : x); p < xEnd; p++ )	occupied[p] = 1;
			}
			x += w;
		}
	}
	ReleaseHdcC();

	//	20%～80%の区間で最長の全行連続空白ギャップを探す
	INT scanBegin = (part.iDotW * 20) / 100;
	INT scanEnd   = (part.iDotW * 80) / 100;
	INT bestStart = -1, bestLen = 0;
	INT curStart  = -1, curLen  = 0;

	for( INT p = scanBegin; p <= scanEnd; p++ )
	{
		if( p < part.iDotW && 0 == occupied[p] )
		{
			if( curStart < 0 )	curStart = p;
			curLen++;
		}
		else
		{
			if( curLen > bestLen )
			{
				bestLen   = curLen;
				bestStart = curStart;
			}
			curStart = -1;
			curLen   = 0;
		}
	}
	if( curLen > bestLen )
	{
		bestLen   = curLen;
		bestStart = curStart;
	}

	if( bestLen < 8 || bestStart < 0 )	return;

	INT gapMid = bestStart + (bestLen / 2);

	vector< vector< pair<INT, TCHAR> > > leftRows( (size_t)nLines ), rightRows( (size_t)nLines );
	INT lMinX = 999999, lMaxX = -1, lMinY = 999999, lMaxY = -1;
	INT rMinX = 999999, rMaxX = -1, rMinY = 999999, rMaxY = -1;

	GetHdcC();
	for( INT r = 0; r < nLines; r++ )
	{
		for( size_t i = 0; i < charsPerRow[r].size(); i++ )
		{
			INT x  = charsPerRow[r][i].first;
			TCHAR ch = charsPerRow[r][i].second;
			INT w  = ViewLetterWidthGetC( ch );
			INT cx = x + (w / 2);
			if( cx < gapMid )
			{
				leftRows[r].push_back( make_pair( x, ch ) );
				if( x < lMinX )		lMinX = x;
				if( x + w > lMaxX )	lMaxX = x + w;
				if( r < lMinY )		lMinY = r;
				if( r > lMaxY )		lMaxY = r;
			}
			else
			{
				rightRows[r].push_back( make_pair( x, ch ) );
				if( x < rMinX )		rMinX = x;
				if( x + w > rMaxX )	rMaxX = x + w;
				if( r < rMinY )		rMinY = r;
				if( r > rMaxY )		rMaxY = r;
			}
		}
	}
	ReleaseHdcC();

	if( lMaxX <= lMinX || rMaxX <= rMinX || lMinY > lMaxY || rMinY > rMaxY )	return;

	part.bIsEyePair  = TRUE;
	part.iLeftOffX   = lMinX;
	part.iLeftOffY   = lMinY;
	part.iRightOffX  = rMinX;
	part.iRightOffY  = rMinY;

	BuildSideEyeAA( leftRows,  lMinX, lMaxX, lMinY, lMaxY, part.wsLeftAA,  &part.iLeftW,  &part.iLeftH );
	BuildSideEyeAA( rightRows, rMinX, rMaxX, rMinY, rMaxY, part.wsRightAA, &part.iRightW, &part.iRightH );
}
//-------------------------------------------------------------------------------------------------

/*!
	パーツの縮小サムネイルビットマップを生成する
*/
static HBITMAP MontageCreateThumbBitmap( const MONTAGE_PART& part )
{
	HDC hScreenDC = GetDC( NULL );
	HDC hSrcDC    = CreateCompatibleDC( hScreenDC );
	HDC hDstDC    = CreateCompatibleDC( hScreenDC );

	INT srcW = (part.iDotW > 20) ? part.iDotW : 20;
	INT srcH = (part.iLineH > 0) ? (part.iLineH * LINE_HEIGHT) : LINE_HEIGHT;
	if( srcW > 640 )	srcW = 640;
	if( srcH > 480 )	srcH = 480;

	HBITMAP hSrcBmp = CreateCompatibleBitmap( hScreenDC, srcW, srcH );
	HBITMAP hOldSrc = (HBITMAP)SelectObject( hSrcDC, hSrcBmp );
	HFONT   hOldFnt = (HFONT)SelectObject( hSrcDC, ghAaFont );

	RECT rcSrc = { 0, 0, srcW, srcH };
	HBRUSH hBg = CreateSolidBrush( RGB(255, 255, 225) );
	FillRect( hSrcDC, &rcSrc, hBg );
	DeleteObject( hBg );

	SetBkMode( hSrcDC, TRANSPARENT );
	SetTextColor( hSrcDC, RGB(0, 0, 0) );

	vector<wstring> lines = SplitAALines( part.wsAA );
	for( size_t r = 0; r < lines.size(); r++ )
	{
		if( !lines[r].empty() )
		{
			TextOut( hSrcDC, 0, (INT)r * LINE_HEIGHT, lines[r].c_str(), (INT)lines[r].size() );
		}
	}

	HBITMAP hDstBmp = CreateCompatibleBitmap( hScreenDC, MTG_THUMB_W, MTG_THUMB_H );
	HBITMAP hOldDst = (HBITMAP)SelectObject( hDstDC, hDstBmp );
	RECT rcDst = { 0, 0, MTG_THUMB_W, MTG_THUMB_H };
	HBRUSH hBg2 = CreateSolidBrush( RGB(255, 255, 225) );
	FillRect( hDstDC, &rcDst, hBg2 );
	DeleteObject( hBg2 );

	//	アスペクト比を維持しつつ中央へフィット描画
	DOUBLE sx = (DOUBLE)(MTG_THUMB_W - 6) / (DOUBLE)srcW;
	DOUBLE sy = (DOUBLE)(MTG_THUMB_H - 6) / (DOUBLE)srcH;
	DOUBLE sc = (sx < sy) ? sx : sy;
	if( sc > 1.0 )	sc = 1.0;

	INT drawW = (INT)(srcW * sc);
	INT drawH = (INT)(srcH * sc);
	if( drawW < 1 )	drawW = 1;
	if( drawH < 1 )	drawH = 1;
	INT drawX = (MTG_THUMB_W - drawW) / 2;
	INT drawY = (MTG_THUMB_H - drawH) / 2;

	SetStretchBltMode( hDstDC, HALFTONE );
	StretchBlt( hDstDC, drawX, drawY, drawW, drawH, hSrcDC, 0, 0, srcW, srcH, SRCCOPY );

	SelectObject( hSrcDC, hOldFnt );
	SelectObject( hSrcDC, hOldSrc );
	SelectObject( hDstDC, hOldDst );
	DeleteObject( hSrcBmp );
	DeleteDC( hSrcDC );
	DeleteDC( hDstDC );
	ReleaseDC( NULL, hScreenDC );

	return hDstBmp;
}
//-------------------------------------------------------------------------------------------------

static VOID MontageFreeAllParts( VOID )
{
	for( size_t i = 0; i < gvcAllParts.size(); i++ )
	{
		if( gvcAllParts[i].hThumbBmp )
		{
			DeleteObject( gvcAllParts[i].hThumbBmp );
			gvcAllParts[i].hThumbBmp = NULL;
		}
	}
	gvcAllParts.clear();
	gvcFilteredIdx.clear();
	giCurPartIdx = -1;
}
//-------------------------------------------------------------------------------------------------

static HRESULT MontageOpenDb( VOID )
{
	CONST CHAR cacTable[] = "CREATE TABLE MontageParts ( id INTEGER PRIMARY KEY, category INTEGER, direction INTEGER, dot_w INTEGER, line_h INTEGER, is_pair INTEGER, vec_idx INTEGER )";
	sqlite3_stmt* stmt = NULL;

	if( gpMontageDb )
	{
		sqlite3_close( gpMontageDb );
		gpMontageDb = NULL;
	}

	if( SQLITE_OK != sqlite3_open( ":memory:", &gpMontageDb ) )	return E_FAIL;

	if( SQLITE_OK != sqlite3_prepare_v2( gpMontageDb, cacTable, -1, &stmt, NULL ) )	return E_FAIL;
	sqlite3_step( stmt );
	sqlite3_finalize( stmt );

	return S_OK;
}
//-------------------------------------------------------------------------------------------------

/*!
	単一の .ast ファイルを読み込み、パーツ一覧へ追加する
*/
static VOID MontageLoadAstFile( LPCTSTR ptFullPath, LPCTSTR ptFileName )
{
	HANDLE hFile = CreateFile( ptFullPath, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL );
	if( INVALID_HANDLE_VALUE == hFile )	return;

	DWORD dwSize = GetFileSize( hFile, NULL );
	if( 0 == dwSize || INVALID_FILE_SIZE == dwSize )
	{
		CloseHandle( hFile );
		return;
	}

	LPSTR pcBuf = (LPSTR)malloc( dwSize + 2 );
	if( !pcBuf )
	{
		CloseHandle( hFile );
		return;
	}

	DWORD dwRead = 0;
	ReadFile( hFile, pcBuf, dwSize, &dwRead, NULL );
	CloseHandle( hFile );
	pcBuf[dwRead] = '\0';

	LPTSTR ptWide = SjisDecodeAlloc( pcBuf );
	FREE( pcBuf );
	if( !ptWide )	return;

	wstring wsFileText( ptWide );
	FREE( ptWide );

	vector<wstring> rawLines = SplitAALines( wsFileText );
	//	SplitAALinesは末尾空行を削るが、見出し区切りで処理する
	BOOLEAN bInPage = FALSE;
	wstring wsHeader;
	wstring wsBody;

	auto flushPage = [&]() {
		if( !bInPage )	return;
		//	末尾空行を削った実AAを作成
		vector<wstring> bodyLines = SplitAALines( wsBody );
		if( bodyLines.empty() )	return;
		wstring wsCleanAA;
		for( size_t k = 0; k < bodyLines.size(); k++ )
		{
			wsCleanAA += bodyLines[k];
			if( k + 1 < bodyLines.size() )	wsCleanAA += CH_CRLFW;
		}
		if( wsCleanAA.empty() )	return;

		MONTAGE_PART part;
		ParsePartMetaHeader( wsHeader, ptFileName, part );
		part.wsAA = wsCleanAA;
		MontageMeasureAA( part.wsAA, &part.iDotW, &part.iLineH );
		if( part.iDotW <= 0 || part.iLineH <= 0 )	return;

		MontageSplitEyes( part );
		part.hThumbBmp = NULL;	//	大量プリセットでも起動を高速化しGDI資源を節約するため描画時に遅延生成
		gvcAllParts.push_back( part );
	};

	for( size_t i = 0; i < rawLines.size(); i++ )
	{
		const wstring& ln = rawLines[i];
		if( 0 == ln.compare( 0, 5, TEXT("[AA][") ) )
		{
			flushPage();
			size_t rbr = ln.find( TEXT(']'), 5 );
			wsHeader = (rbr != wstring::npos) ? ln.substr( 5, rbr - 5 ) : ln.substr( 5 );
			wsBody.clear();
			bInPage = TRUE;
		}
		else if( bInPage )
		{
			wsBody += ln;
			wsBody += CH_CRLFW;
		}
	}
	flushPage();
}
//-------------------------------------------------------------------------------------------------

static VOID MontageLoadAllParts( VOID )
{
	MontageFreeAllParts();
	if( FAILED( MontageOpenDb() ) )	return;

	TCHAR atSearch[MAX_PATH];
	StringCchCopy( atSearch, MAX_PATH, gatPartsDir );
	PathAppend( atSearch, TEXT("*.ast") );

	WIN32_FIND_DATA fd;
	HANDLE hFind = FindFirstFile( atSearch, &fd );
	if( INVALID_HANDLE_VALUE != hFind )
	{
		do
		{
			if( !(fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) )
			{
				TCHAR atFull[MAX_PATH];
				StringCchCopy( atFull, MAX_PATH, gatPartsDir );
				PathAppend( atFull, fd.cFileName );
				MontageLoadAstFile( atFull, fd.cFileName );
			}
		}while( FindNextFile( hFind, &fd ) );
		FindClose( hFind );
	}

	sqlite3_exec( gpMontageDb, "BEGIN TRANSACTION", NULL, NULL, NULL );
	sqlite3_stmt* stmt = NULL;
	CONST CHAR cacIns[] = "INSERT INTO MontageParts (category, direction, dot_w, line_h, is_pair, vec_idx) VALUES (?, ?, ?, ?, ?, ?)";
	if( SQLITE_OK == sqlite3_prepare_v2( gpMontageDb, cacIns, -1, &stmt, NULL ) )
	{
		for( size_t i = 0; i < gvcAllParts.size(); i++ )
		{
			sqlite3_reset( stmt );
			sqlite3_bind_int( stmt, 1, gvcAllParts[i].iCategory );
			sqlite3_bind_int( stmt, 2, gvcAllParts[i].iDirection );
			sqlite3_bind_int( stmt, 3, gvcAllParts[i].iDotW );
			sqlite3_bind_int( stmt, 4, gvcAllParts[i].iLineH );
			sqlite3_bind_int( stmt, 5, gvcAllParts[i].bIsEyePair ? 1 : 0 );
			sqlite3_bind_int( stmt, 6, (INT)i );
			sqlite3_step( stmt );
		}
		sqlite3_finalize( stmt );
	}
	sqlite3_exec( gpMontageDb, "COMMIT TRANSACTION", NULL, NULL, NULL );
}
//-------------------------------------------------------------------------------------------------

static VOID MontageQueryParts( VOID )
{
	gvcFilteredIdx.clear();
	if( !gpMontageDb || !ghMontageWnd )	return;

	INT tabIdx = ghMontageTabWnd ? TabCtrl_GetCurSel( ghMontageTabWnd ) : 0;
	if( tabIdx < 0 || tabIdx >= MTG_TAB_COUNT )	tabIdx = 0;
	INT selCat = gTabToCat[tabIdx];
	INT selDir = (INT)ComboBox_GetCurSel( GetDlgItem( ghMontageWnd, IDC_MTG_DIR ) );
	if( selDir < 0 )	selDir = 0;
	if( MTG_CAT_MANPU == selCat || MTG_CAT_FUKIDASHI == selCat )	selDir = 0;

	string sql = "SELECT vec_idx FROM MontageParts WHERE 1=1";
	if( selCat > 0 )	sql += " AND category = ?1";
	if( selDir > 0 )	sql += " AND direction = ?2";

	BOOLEAN bFilterBySize = (gbSyncSize && gbHasSelRect && gSelW > 0 && gSelH > 0) ? TRUE : FALSE;
	if( bFilterBySize )
	{
		if( gbStrictSize )
		{
			sql += " AND dot_w <= ?3 AND line_h <= ?4";
		}
		else
		{
			sql += " AND dot_w <= ?5 AND line_h <= ?6";
		}
		sql += " ORDER BY ABS(dot_w - ?3) + ABS(line_h - ?4) * 18 ASC, id ASC";
	}
	else
	{
		sql += " ORDER BY category ASC, id ASC";
	}

	sqlite3_stmt* stmt = NULL;
	if( SQLITE_OK == sqlite3_prepare_v2( gpMontageDb, sql.c_str(), -1, &stmt, NULL ) )
	{
		if( selCat > 0 )	sqlite3_bind_int( stmt, 1, selCat );
		if( selDir > 0 )	sqlite3_bind_int( stmt, 2, selDir );
		if( bFilterBySize )
		{
			sqlite3_bind_int( stmt, 3, gSelW );
			sqlite3_bind_int( stmt, 4, gSelH );
			if( !gbStrictSize )
			{
				sqlite3_bind_int( stmt, 5, gSelW + 10 );
				sqlite3_bind_int( stmt, 6, gSelH + 1 );
			}
		}

		while( SQLITE_ROW == sqlite3_step( stmt ) )
		{
			gvcFilteredIdx.push_back( sqlite3_column_int( stmt, 0 ) );
		}
		sqlite3_finalize( stmt );
	}

	//	ヘッダラベル更新
	TCHAR atInfo[SUB_STRING];
	if( gbHasSelRect && gSelW > 0 && gSelH > 0 )
	{
		StringCchPrintf( atInfo, SUB_STRING,
			TEXT("選択範囲: %ddot x %d行 (X=%d, L=%d)  [候補: %d件]"),
			gSelW, gSelH, gSelX, gSelY + 1, (INT)gvcFilteredIdx.size() );
	}
	else
	{
		StringCchPrintf( atInfo, SUB_STRING,
			TEXT("選択範囲: なし（キャレット基準 X=%d, L=%d）  [全パーツ: %d件]"),
			gdDocXdot, gdDocLine + 1, (INT)gvcFilteredIdx.size() );
	}
	SetWindowText( GetDlgItem( ghMontageWnd, IDC_MTG_INFO ), atInfo );

	giScrollPos = 0;
	if( ghMontageListWnd )
	{
		RECT rc;
		GetClientRect( ghMontageListWnd, &rc );
		SendMessage( ghMontageListWnd, WM_SIZE, 0, MAKELPARAM( rc.right, rc.bottom ) );
		InvalidateRect( ghMontageListWnd, NULL, TRUE );
	}
}
//-------------------------------------------------------------------------------------------------

static VOID MontageUpdateControlsState( VOID )
{
	if( !ghMontageWnd )	return;

	BOOLEAN bHasPreview = (ghMontageViewWnd && IsWindowVisible( ghMontageViewWnd ) && giCurPartIdx >= 0 && giCurPartIdx < (INT)gvcAllParts.size()) ? TRUE : FALSE;
	BOOLEAN bPair = (bHasPreview && gvcAllParts[giCurPartIdx].bIsEyePair) ? TRUE : FALSE;

	if( !bPair )	giEyeTarget = MTG_EYE_BOTH;

	CheckRadioButton( ghMontageWnd, IDC_MTG_EYE_BOTH, IDC_MTG_EYE_R, IDC_MTG_EYE_BOTH + giEyeTarget );

	EnableWindow( GetDlgItem( ghMontageWnd, IDC_MTG_EYE_BOTH ), bPair );
	EnableWindow( GetDlgItem( ghMontageWnd, IDC_MTG_EYE_L ),    bPair );
	EnableWindow( GetDlgItem( ghMontageWnd, IDC_MTG_EYE_R ),    bPair );
	EnableWindow( GetDlgItem( ghMontageWnd, IDC_MTG_NARROW ),   bPair );
	EnableWindow( GetDlgItem( ghMontageWnd, IDC_MTG_WIDEN ),    bPair );

	EnableWindow( GetDlgItem( ghMontageWnd, IDC_MTG_OVERWRITE ), bHasPreview );
	EnableWindow( GetDlgItem( ghMontageWnd, IDC_MTG_INSERT ),    bHasPreview );
	EnableWindow( GetDlgItem( ghMontageWnd, IDC_MTG_CANCEL ),    bHasPreview );
}
//-------------------------------------------------------------------------------------------------

static VOID MontageGetPreviewBounds( const MONTAGE_PART& part, PINT pMinX, PINT pMinY, PINT pMaxX, PINT pMaxY )
{
	if( part.bIsEyePair )
	{
		INT x1 = (gLeftX < gRightX) ? gLeftX : gRightX;
		INT y1 = (gLeftY < gRightY) ? gLeftY : gRightY;
		INT x2 = ((gLeftX + part.iLeftW) > (gRightX + part.iRightW)) ? (gLeftX + part.iLeftW) : (gRightX + part.iRightW);
		INT y2 = ((gLeftY + part.iLeftH) > (gRightY + part.iRightH)) ? (gLeftY + part.iLeftH) : (gRightY + part.iRightH);
		*pMinX = x1;
		*pMinY = y1;
		*pMaxX = x2;
		*pMaxY = y2;
	}
	else
	{
		*pMinX = gCurX;
		*pMinY = gCurY;
		*pMaxX = gCurX + part.iDotW;
		*pMaxY = gCurY + part.iLineH;
	}
}
//-------------------------------------------------------------------------------------------------

static VOID MontageUpdatePreviewWindow( VOID )
{
	if( !ghMontageViewWnd || giCurPartIdx < 0 || giCurPartIdx >= (INT)gvcAllParts.size() )	return;

	const MONTAGE_PART& part = gvcAllParts[giCurPartIdx];
	INT minX = 0, minY = 0, maxX = 0, maxY = 0;
	MontageGetPreviewBounds( part, &minX, &minY, &maxX, &maxY );

	INT wPx = (maxX - minX) + MTG_VIEW_MARGIN * 2;
	INT hPx = (maxY - minY) * LINE_HEIGHT + MTG_VIEW_MARGIN * 2;
	if( wPx < 24 )	wPx = 24;
	if( hPx < LINE_HEIGHT + MTG_VIEW_MARGIN * 2 )	hPx = LINE_HEIGHT + MTG_VIEW_MARGIN * 2;

	RECT vwRect;
	GetWindowRect( ghViewWnd, &vwRect );
	INT scrX = (vwRect.left + LINENUM_WID) + (minX - gdHideXdot) - MTG_VIEW_MARGIN;
	INT scrY = (vwRect.top  + RULER_AREA)  + ((minY - gdViewTopLine) * LINE_HEIGHT) - MTG_VIEW_MARGIN;

	SetWindowPos( ghMontageViewWnd, HWND_TOP, scrX, scrY, wPx, hPx, SWP_NOACTIVATE | SWP_SHOWWINDOW );
	InvalidateRect( ghMontageViewWnd, NULL, TRUE );

	TCHAR atStat[SUB_STRING];
	if( part.bIsEyePair )
	{
		CONST TCHAR* tName = (giEyeTarget == MTG_EYE_LEFT) ? TEXT("左目") : ((giEyeTarget == MTG_EYE_RIGHT) ? TEXT("右目") : TEXT("両目"));
		StringCchPrintf( atStat, SUB_STRING, TEXT("モンタージュ[%s] 左(%d,%d) 右(%d,%d)"),
			tName, gLeftX, gLeftY + 1, gRightX, gRightY + 1 );
	}
	else
	{
		StringCchPrintf( atStat, SUB_STRING, TEXT("モンタージュ X=%d[dot] L=%d[line]"), gCurX, gCurY + 1 );
	}
	MainStatusBarSetText( SB_LAYER, atStat );
}
//-------------------------------------------------------------------------------------------------

static VOID MontageStartPreview( INT vecIdx )
{
	if( vecIdx < 0 || vecIdx >= (INT)gvcAllParts.size() )	return;

	giCurPartIdx = vecIdx;
	const MONTAGE_PART& part = gvcAllParts[vecIdx];

	INT baseX = (gbHasSelRect && gSelW > 0) ? gSelX : gdDocXdot;
	INT baseY = (gbHasSelRect && gSelH > 0) ? gSelY : gdDocLine;

	if( part.bIsEyePair )
	{
		gLeftX  = baseX + part.iLeftOffX;
		gLeftY  = baseY + part.iLeftOffY;
		gRightX = baseX + part.iRightOffX;
		gRightY = baseY + part.iRightOffY;
		giEyeTarget = MTG_EYE_BOTH;
	}
	else
	{
		gCurX = baseX;
		gCurY = baseY;
		giEyeTarget = MTG_EYE_BOTH;
	}

	if( !ghMontageViewWnd )
	{
		ghMontageViewWnd = CreateWindowEx(
			WS_EX_TOOLWINDOW | WS_EX_LAYERED,
			MONTAGEVIEW_CLASS,
			TEXT("MontagePreview"),
			WS_POPUP,
			0, 0, 100, 100,
			ghPrntWnd, NULL, ghMtgInst, NULL );
		BYTE alpha = gbAlpha ? gbAlpha : 210;
		SetLayeredWindowAttributes( ghMontageViewWnd, 0, alpha, LWA_ALPHA );
	}

	MontageUpdatePreviewWindow();
	MontageUpdateControlsState();
	if( ghMontageListWnd )	InvalidateRect( ghMontageListWnd, NULL, FALSE );
}
//-------------------------------------------------------------------------------------------------

static VOID MontageClosePreview( VOID )
{
	if( ghMontageViewWnd )
	{
		ShowWindow( ghMontageViewWnd, SW_HIDE );
	}
	giCurPartIdx = -1;
	MainStatusBarSetText( SB_LAYER, TEXT("") );
	MontageUpdateControlsState();
	if( ghMontageListWnd )	InvalidateRect( ghMontageListWnd, NULL, FALSE );
}
//-------------------------------------------------------------------------------------------------

static VOID MontageMovePreviewByDelta( INT dxDot, INT dyLine )
{
	if( giCurPartIdx < 0 || giCurPartIdx >= (INT)gvcAllParts.size() )	return;
	const MONTAGE_PART& part = gvcAllParts[giCurPartIdx];

	if( part.bIsEyePair )
	{
		if( MTG_EYE_BOTH == giEyeTarget || MTG_EYE_LEFT == giEyeTarget )
		{
			gLeftX += dxDot;
			gLeftY += dyLine;
			if( gLeftX < 0 )	gLeftX = 0;
			if( gLeftY < 0 )	gLeftY = 0;
		}
		if( MTG_EYE_BOTH == giEyeTarget || MTG_EYE_RIGHT == giEyeTarget )
		{
			gRightX += dxDot;
			gRightY += dyLine;
			if( gRightX < 0 )	gRightX = 0;
			if( gRightY < 0 )	gRightY = 0;
		}
	}
	else
	{
		gCurX += dxDot;
		gCurY += dyLine;
		if( gCurX < 0 )	gCurX = 0;
		if( gCurY < 0 )	gCurY = 0;
	}
	MontageUpdatePreviewWindow();
}
//-------------------------------------------------------------------------------------------------

static VOID MontageAdjustEyeGap( INT delta )
{
	if( giCurPartIdx < 0 || giCurPartIdx >= (INT)gvcAllParts.size() )	return;
	if( !gvcAllParts[giCurPartIdx].bIsEyePair )	return;

	gLeftX  -= delta;
	gRightX += delta;
	if( gLeftX  < 0 )	gLeftX  = 0;
	if( gRightX < 0 )	gRightX = 0;
	MontageUpdatePreviewWindow();
}
//-------------------------------------------------------------------------------------------------

static VOID MontageCycleEyeTarget( VOID )
{
	if( giCurPartIdx < 0 || giCurPartIdx >= (INT)gvcAllParts.size() )	return;
	if( !gvcAllParts[giCurPartIdx].bIsEyePair )	return;

	giEyeTarget = (giEyeTarget + 1) % 3;
	MontageUpdateControlsState();
	MontageUpdatePreviewWindow();
}
//-------------------------------------------------------------------------------------------------

/*!
	既存 LayerBox の非表示インスタンスを使ってパーツを1～2回で安全に合成する
*/
static HRESULT MontageApplySinglePiece( HWND hLyr, UINT cmdID, const wstring& wsAA, INT docX, INT docLine )
{
	if( wsAA.empty() )	return S_FALSE;

	RECT vwRect;
	GetWindowRect( ghViewWnd, &vwRect );
	LONG scrX = (vwRect.left + LINENUM_WID) + (docX - gdHideXdot);
	LONG scrY = (vwRect.top  + RULER_AREA)  + ((docLine - gdViewTopLine) * LINE_HEIGHT);

	LayerStringReplace( hLyr, (LPTSTR)wsAA.c_str() );
	if( gbTransparent )	LayerTransparentToggle( hLyr, 1 );
	else				LayerTransparentToggle( hLyr, 0 );

	LayerBoxPositionChange( hLyr, scrX, scrY );

	INT iX = 0, iY = 0;
	return LayerContentsImportable( hLyr, cmdID, &iX, &iY, D_INVISI );
}
//-------------------------------------------------------------------------------------------------

static HRESULT MontageApplyToEditor( BOOLEAN bOverwrite )
{
	if( giCurPartIdx < 0 || giCurPartIdx >= (INT)gvcAllParts.size() )	return E_FAIL;

	const MONTAGE_PART& part = gvcAllParts[giCurPartIdx];
	UINT cmd = bOverwrite ? IDM_LYB_OVERRIDE : IDM_LYB_INSERT;

	//	貼り付け前の選択状態を安全解除（ただし必要行への自動補完はLayerContentsImportableが面倒見る）
	ViewSelPageAll( -1 );

	HWND hLyr = LayerBoxVisibalise( ghMtgInst, TEXT(" "), 0x10 );
	if( !hLyr )	return E_FAIL;

	if( part.bIsEyePair )
	{
		//	右側（X座標が大きい方）から先に貼ることで、左側編集に伴う横位置ズレを防ぐ
		if( gRightX >= gLeftX )
		{
			MontageApplySinglePiece( hLyr, cmd, part.wsRightAA, gRightX, gRightY );
			MontageApplySinglePiece( hLyr, cmd, part.wsLeftAA,  gLeftX,  gLeftY );
		}
		else
		{
			MontageApplySinglePiece( hLyr, cmd, part.wsLeftAA,  gLeftX,  gLeftY );
			MontageApplySinglePiece( hLyr, cmd, part.wsRightAA, gRightX, gRightY );
		}
	}
	else
	{
		MontageApplySinglePiece( hLyr, cmd, part.wsAA, gCurX, gCurY );
	}

	DestroyWindow( hLyr );

	ViewRedrawSetLine( -1 );
	DocPageInfoRenew( -1, 1 );
	MontageClosePreview();
	if( gbFreeRectActive )	MontageFreeSelClear();

	return S_OK;
}
//-------------------------------------------------------------------------------------------------

/*!
	初期起動・終了処理
*/
INT MontageInitialise( LPTSTR ptExePath, HINSTANCE hInstance )
{
	WNDCLASSEX wcex;

	if( ptExePath && hInstance )
	{
		ghMtgInst = hInstance;
		StringCchCopy( gatPartsDir, MAX_PATH, ptExePath );
		PathAppend( gatPartsDir, TEXT("MontageParts") );
		CreateDirectory( gatPartsDir, NULL );

		ZeroMemory( &wcex, sizeof(wcex) );
		wcex.cbSize        = sizeof(WNDCLASSEX);
		wcex.style         = CS_HREDRAW | CS_VREDRAW;
		wcex.lpfnWndProc   = MontageCtrlProc;
		wcex.hInstance     = hInstance;
		wcex.hCursor       = LoadCursor( NULL, IDC_ARROW );
		wcex.hbrBackground = (HBRUSH)(COLOR_BTNFACE + 1);
		wcex.lpszClassName = MONTAGECTRL_CLASS;
		gMtgCtrlAtom = RegisterClassEx( &wcex );

		ZeroMemory( &wcex, sizeof(wcex) );
		wcex.cbSize        = sizeof(WNDCLASSEX);
		wcex.style         = CS_HREDRAW | CS_VREDRAW;
		wcex.lpfnWndProc   = MontageListProc;
		wcex.hInstance     = hInstance;
		wcex.hCursor       = LoadCursor( NULL, IDC_ARROW );
		wcex.hbrBackground = (HBRUSH)GetStockObject( WHITE_BRUSH );
		wcex.lpszClassName = MONTAGELIST_CLASS;
		gMtgListAtom = RegisterClassEx( &wcex );

		ZeroMemory( &wcex, sizeof(wcex) );
		wcex.cbSize        = sizeof(WNDCLASSEX);
		wcex.style         = CS_HREDRAW | CS_VREDRAW;
		wcex.lpfnWndProc   = MontageViewProc;
		wcex.hInstance     = hInstance;
		wcex.hCursor       = LoadCursor( NULL, IDC_SIZEALL );
		wcex.hbrBackground = NULL;
		wcex.lpszClassName = MONTAGEVIEW_CLASS;
		gMtgViewAtom = RegisterClassEx( &wcex );

		ZeroMemory( &wcex, sizeof(wcex) );
		wcex.cbSize        = sizeof(WNDCLASSEX);
		wcex.style         = CS_HREDRAW | CS_VREDRAW;
		wcex.lpfnWndProc   = MontageRegProc;
		wcex.hInstance     = hInstance;
		wcex.hCursor       = LoadCursor( NULL, IDC_ARROW );
		wcex.hbrBackground = (HBRUSH)(COLOR_BTNFACE + 1);
		wcex.lpszClassName = MONTAGEREG_CLASS;
		gMtgRegAtom = RegisterClassEx( &wcex );

		ZeroMemory( &wcex, sizeof(wcex) );
		wcex.cbSize        = sizeof(WNDCLASSEX);
		wcex.style         = CS_HREDRAW | CS_VREDRAW;
		wcex.lpfnWndProc   = MontageTextProc;
		wcex.hInstance     = hInstance;
		wcex.hCursor       = LoadCursor( NULL, IDC_ARROW );
		wcex.hbrBackground = (HBRUSH)(COLOR_BTNFACE + 1);
		wcex.lpszClassName = MONTAGETEXT_CLASS;
		gMtgTextAtom = RegisterClassEx( &wcex );

		ghUiFont = (HFONT)GetStockObject( DEFAULT_GUI_FONT );
		MontageLoadAllParts();
		return 1;
	}
	else
	{
		MontageClosePreview();
		if( ghFreeTextWnd ){	DestroyWindow( ghFreeTextWnd );		ghFreeTextWnd    = NULL;	}
		if( ghMontageViewWnd ){	DestroyWindow( ghMontageViewWnd );	ghMontageViewWnd = NULL;	}
		if( ghMontageWnd ){		DestroyWindow( ghMontageWnd );		ghMontageWnd     = NULL;	}
		MontageFreeAllParts();
		if( gpMontageDb ){	sqlite3_close( gpMontageDb );	gpMontageDb = NULL;	}
		return 0;
	}
}
//-------------------------------------------------------------------------------------------------

HWND MontageWindowCreate( HINSTANCE hInst, HWND hPrntWnd )
{
	gbMtgHiddenByMin = FALSE;
	if( ghMontageWnd )
	{
		ShowWindow( ghMontageWnd, SW_SHOW );
		SetForegroundWindow( ghMontageWnd );
		MontageNotifySelectionChanged();
		return ghMontageWnd;
	}

	RECT rcPrnt;
	GetWindowRect( hPrntWnd, &rcPrnt );
	INT wndW = 460;
	INT wndH = 620;
	INT xPos = rcPrnt.right - wndW - 24;
	INT yPos = rcPrnt.top + 80;
	if( xPos < 0 )	xPos = 40;

	ghMontageWnd = CreateWindowEx(
		WS_EX_TOOLWINDOW,
		MONTAGECTRL_CLASS,
		TEXT("AAモンタージュ"),
		WS_POPUP | WS_CAPTION | WS_SYSMENU | WS_THICKFRAME | WS_VISIBLE,
		xPos, yPos, wndW, wndH,
		hPrntWnd, NULL, hInst ? hInst : ghMtgInst, NULL );

	MontageNotifySelectionChanged();
	MontageUpdateControlsState();
	return ghMontageWnd;
}
//-------------------------------------------------------------------------------------------------

HRESULT MontageMoveFromView( HWND hWnd, UINT state )
{
	if( SIZE_MINIMIZED == state )
	{
		if( ghMontageWnd && IsWindowVisible( ghMontageWnd ) )
		{
			gbMtgHiddenByMin = TRUE;
			ShowWindow( ghMontageWnd, SW_HIDE );
		}
		if( ghMontageViewWnd && IsWindowVisible( ghMontageViewWnd ) )
		{
			ShowWindow( ghMontageViewWnd, SW_HIDE );
		}
		if( ghFreeTextWnd && IsWindowVisible( ghFreeTextWnd ) )
		{
			gbFreeTextHiddenByMin = TRUE;
			ShowWindow( ghFreeTextWnd, SW_HIDE );
		}
	}
	else
	{
		if( gbMtgHiddenByMin )
		{
			gbMtgHiddenByMin = FALSE;
			if( ghMontageWnd )	ShowWindow( ghMontageWnd, SW_SHOWNOACTIVATE );
		}
		if( ghMontageWnd && IsWindowVisible( ghMontageWnd ) && ghMontageViewWnd && giCurPartIdx >= 0 )
		{
			MontageUpdatePreviewWindow();
		}
		if( gbFreeTextHiddenByMin )
		{
			gbFreeTextHiddenByMin = FALSE;
			if( ghFreeTextWnd )	MontageUpdateFreeTextPos();
		}
		else if( ghFreeTextWnd && IsWindowVisible( ghFreeTextWnd ) )
		{
			MontageUpdateFreeTextPos();
		}
	}
	return S_OK;
}
//-------------------------------------------------------------------------------------------------

VOID MontageNotifySelectionChanged( VOID )
{
	INT x = 0, y = 0, w = 0, h = 0;
	gbHasSelRect = ViewSelRectGet( &x, &y, &w, &h );
	gSelX = x;
	gSelY = y;
	gSelW = w;
	gSelH = h;

	if( ghMontageWnd && IsWindowVisible( ghMontageWnd ) )
	{
		MontageQueryParts();
	}
}
//-------------------------------------------------------------------------------------------------

static LRESULT CALLBACK MontageCtrlProc( HWND hWnd, UINT msg, WPARAM wParam, LPARAM lParam )
{
	switch( msg )
	{
		case WM_CREATE:
		{
			HWND hC;
			auto addCtrl = [&]( LPCTSTR cls, LPCTSTR txt, DWORD sty, UINT id ) -> HWND {
				HWND c = CreateWindowEx( 0, cls, txt, WS_CHILD | WS_VISIBLE | sty,
					0, 0, 10, 10, hWnd, (HMENU)(UINT_PTR)id, ghMtgInst, NULL );
				SendMessage( c, WM_SETFONT, (WPARAM)ghUiFont, FALSE );
				return c;
			};

			addCtrl( TEXT("STATIC"), TEXT("選択範囲: 取得中..."), SS_LEFT | SS_CENTERIMAGE, IDC_MTG_INFO );

			ghMontageTabWnd = CreateWindowEx( 0, WC_TABCONTROL, TEXT(""),
				WS_CHILD | WS_VISIBLE | WS_CLIPSIBLINGS | TCS_MULTILINE,
				0, 0, 100, 48, hWnd, (HMENU)(UINT_PTR)IDC_MTG_TAB, ghMtgInst, NULL );
			SendMessage( ghMontageTabWnd, WM_SETFONT, (WPARAM)ghUiFont, FALSE );
			for( INT i = 0; i < MTG_TAB_COUNT; i++ )
			{
				TCITEM tci;
				ZeroMemory( &tci, sizeof(tci) );
				tci.mask    = TCIF_TEXT;
				tci.pszText = (LPTSTR)gatCatNames[gTabToCat[i]];
				TabCtrl_InsertItem( ghMontageTabWnd, i, &tci );
			}
			TabCtrl_SetCurSel( ghMontageTabWnd, 0 );

			hC = addCtrl( TEXT("COMBOBOX"), TEXT(""), CBS_DROPDOWNLIST | WS_VSCROLL, IDC_MTG_DIR );
			for( INT i = 0; i <= MTG_DIR_BACK; i++ )	ComboBox_AddString( hC, gatDirNames[i] );
			ComboBox_SetCurSel( hC, 0 );

			addCtrl( TEXT("BUTTON"), TEXT("選択を登録"), BS_PUSHBUTTON, IDC_MTG_REG );
			addCtrl( TEXT("BUTTON"), TEXT("再読込"),     BS_PUSHBUTTON, IDC_MTG_RELOAD );

			hC = addCtrl( TEXT("BUTTON"), TEXT("選択サイズ連動"), BS_AUTOCHECKBOX, IDC_MTG_SYNC );
			Button_SetCheck( hC, gbSyncSize ? BST_CHECKED : BST_UNCHECKED );

			hC = addCtrl( TEXT("BUTTON"), TEXT("厳密サイズのみ"), BS_AUTOCHECKBOX, IDC_MTG_STRICT );
			Button_SetCheck( hC, gbStrictSize ? BST_CHECKED : BST_UNCHECKED );

			ghMontageListWnd = CreateWindowEx( WS_EX_CLIENTEDGE, MONTAGELIST_CLASS, TEXT(""),
				WS_CHILD | WS_VISIBLE | WS_VSCROLL, 0, 0, 100, 100,
				hWnd, (HMENU)(UINT_PTR)IDC_MTG_LIST, ghMtgInst, NULL );

			addCtrl( TEXT("BUTTON"), TEXT("両目"), BS_AUTORADIOBUTTON | WS_GROUP, IDC_MTG_EYE_BOTH );
			addCtrl( TEXT("BUTTON"), TEXT("左目"), BS_AUTORADIOBUTTON, IDC_MTG_EYE_L );
			addCtrl( TEXT("BUTTON"), TEXT("右目"), BS_AUTORADIOBUTTON, IDC_MTG_EYE_R );
			addCtrl( TEXT("BUTTON"), TEXT("← 狭める"), BS_PUSHBUTTON, IDC_MTG_NARROW );
			addCtrl( TEXT("BUTTON"), TEXT("広げる →"), BS_PUSHBUTTON, IDC_MTG_WIDEN );

			hC = addCtrl( TEXT("BUTTON"), TEXT("空白を透過"), BS_AUTOCHECKBOX, IDC_MTG_TRANS );
			Button_SetCheck( hC, gbTransparent ? BST_CHECKED : BST_UNCHECKED );

			addCtrl( TEXT("BUTTON"), TEXT("上書き貼り付け"), BS_PUSHBUTTON, IDC_MTG_OVERWRITE );
			addCtrl( TEXT("BUTTON"), TEXT("挿入貼り付け"),   BS_PUSHBUTTON, IDC_MTG_INSERT );
			addCtrl( TEXT("BUTTON"), TEXT("解除(Esc)"),      BS_PUSHBUTTON, IDC_MTG_CANCEL );

			addCtrl( TEXT("STATIC"),
				TEXT("矢印:1dot / Shift:11dot / Ctrl+Shift:5dot / Tab:両目⇔左⇔右 / Enter:上書き"),
				SS_LEFT | SS_CENTERIMAGE, IDC_MTG_HINT );

			MontageLayoutControls( hWnd );
			return 0;
		}

		case WM_SIZE:
			MontageLayoutControls( hWnd );
			return 0;

		case WM_COMMAND:
		{
			UINT id   = LOWORD( wParam );
			UINT code = HIWORD( wParam );
			switch( id )
			{
				case IDC_MTG_DIR:
					if( CBN_SELCHANGE == code )	MontageQueryParts();
					break;

				case IDC_MTG_SYNC:
					gbSyncSize = (BST_CHECKED == Button_GetCheck( GetDlgItem( hWnd, IDC_MTG_SYNC ) )) ? TRUE : FALSE;
					MontageQueryParts();
					break;

				case IDC_MTG_STRICT:
					gbStrictSize = (BST_CHECKED == Button_GetCheck( GetDlgItem( hWnd, IDC_MTG_STRICT ) )) ? TRUE : FALSE;
					MontageQueryParts();
					break;

				case IDC_MTG_RELOAD:
					MontageClosePreview();
					MontageLoadAllParts();
					MontageQueryParts();
					break;

				case IDC_MTG_REG:
					MontageRegisterFromSelection( hWnd );
					break;

				case IDC_MTG_EYE_BOTH:	giEyeTarget = MTG_EYE_BOTH;  MontageUpdatePreviewWindow();	break;
				case IDC_MTG_EYE_L:		giEyeTarget = MTG_EYE_LEFT;  MontageUpdatePreviewWindow();	break;
				case IDC_MTG_EYE_R:		giEyeTarget = MTG_EYE_RIGHT; MontageUpdatePreviewWindow();	break;

				case IDC_MTG_NARROW:	MontageAdjustEyeGap( -1 );	break;
				case IDC_MTG_WIDEN:		MontageAdjustEyeGap(  1 );	break;

				case IDC_MTG_TRANS:
					gbTransparent = (BST_CHECKED == Button_GetCheck( GetDlgItem( hWnd, IDC_MTG_TRANS ) )) ? TRUE : FALSE;
					break;

				case IDC_MTG_OVERWRITE:	MontageApplyToEditor( TRUE );	break;
				case IDC_MTG_INSERT:	MontageApplyToEditor( FALSE );	break;
				case IDC_MTG_CANCEL:	MontageClosePreview();			break;
			}
			return 0;
		}

		case WM_KEYDOWN:
		{
			BOOLEAN bShift = (0x8000 & GetKeyState( VK_SHIFT ))   ? TRUE : FALSE;
			BOOLEAN bCtrl  = (0x8000 & GetKeyState( VK_CONTROL )) ? TRUE : FALSE;
			INT step = (bShift && bCtrl) ? 5 : (bShift ? 11 : 1);
			switch( wParam )
			{
				case VK_LEFT:	MontageMovePreviewByDelta( -step,  0 );	return 0;
				case VK_RIGHT:	MontageMovePreviewByDelta(  step,  0 );	return 0;
				case VK_UP:		MontageMovePreviewByDelta(  0,    -1 );	return 0;
				case VK_DOWN:	MontageMovePreviewByDelta(  0,     1 );	return 0;
				case VK_TAB:	MontageCycleEyeTarget();				return 0;
				case VK_RETURN:	MontageApplyToEditor( TRUE );			return 0;
				case VK_ESCAPE:	MontageClosePreview();					return 0;
			}
			break;
		}

		case WM_CLOSE:
			gbMtgHiddenByMin = FALSE;
			MontageClosePreview();
			ShowWindow( hWnd, SW_HIDE );
			return 0;

		case WM_NOTIFY:
		{
			NMHDR* pnm = (NMHDR*)lParam;
			if( pnm && pnm->idFrom == IDC_MTG_TAB && pnm->code == TCN_SELCHANGE )
			{
				MontageQueryParts();
				return 0;
			}
			break;
		}

		case WM_DESTROY:
			gbMtgHiddenByMin = FALSE;
			ghMontageWnd     = NULL;
			ghMontageTabWnd  = NULL;
			ghMontageListWnd = NULL;
			return 0;
	}
	return DefWindowProc( hWnd, msg, wParam, lParam );
}
//-------------------------------------------------------------------------------------------------

static VOID MontageLayoutControls( HWND hWnd )
{
	RECT rc;
	GetClientRect( hWnd, &rc );
	INT w = rc.right;
	INT h = rc.bottom;
	INT pad = 8;
	INT cw  = (w > pad * 2) ? (w - pad * 2) : 100;

	MoveWindow( GetDlgItem( hWnd, IDC_MTG_INFO ), pad, 6, cw, 20, TRUE );

	//	フィルタ行1
	MoveWindow( GetDlgItem( hWnd, IDC_MTG_DIR ),    pad, 30, 96, 180, TRUE );
	MoveWindow( GetDlgItem( hWnd, IDC_MTG_REG ),    pad + 104, 29, 96, 24, TRUE );
	MoveWindow( GetDlgItem( hWnd, IDC_MTG_RELOAD ), pad + 206, 29, 76, 24, TRUE );

	//	フィルタ行2
	MoveWindow( GetDlgItem( hWnd, IDC_MTG_SYNC ),   pad, 58, 128, 20, TRUE );
	MoveWindow( GetDlgItem( hWnd, IDC_MTG_STRICT ), pad + 136, 58, 132, 20, TRUE );

	//	カテゴリ専用タブ（漫符・吹き出し含む10タブ・折り返し高さ自動計算）
	INT tabTop = 82;
	INT tabH   = 46;
	if( ghMontageTabWnd )
	{
		MoveWindow( ghMontageTabWnd, pad, tabTop, cw, 56, FALSE );
		INT rows = TabCtrl_GetRowCount( ghMontageTabWnd );
		if( rows < 1 )	rows = 1;
		RECT rcItem = { 0, 0, 0, 22 };
		TabCtrl_GetItemRect( ghMontageTabWnd, 0, &rcItem );
		INT rowH = rcItem.bottom - rcItem.top;
		if( rowH < 20 )	rowH = 22;
		tabH = rows * rowH + 6;
		if( tabH < 26 )	tabH = 26;
		MoveWindow( ghMontageTabWnd, pad, tabTop, cw, tabH, TRUE );
	}

	INT bottomH = 112;
	INT listTop = tabTop + tabH + 4;
	INT listH   = h - listTop - bottomH - pad;
	if( listH < 80 )	listH = 80;
	MoveWindow( ghMontageListWnd, pad, listTop, cw, listH, TRUE );

	INT y1 = listTop + listH + 8;
	MoveWindow( GetDlgItem( hWnd, IDC_MTG_EYE_BOTH ), pad,       y1, 56, 22, TRUE );
	MoveWindow( GetDlgItem( hWnd, IDC_MTG_EYE_L ),    pad + 58,  y1, 56, 22, TRUE );
	MoveWindow( GetDlgItem( hWnd, IDC_MTG_EYE_R ),    pad + 116, y1, 56, 22, TRUE );
	MoveWindow( GetDlgItem( hWnd, IDC_MTG_NARROW ),   pad + 180, y1, 76, 23, TRUE );
	MoveWindow( GetDlgItem( hWnd, IDC_MTG_WIDEN ),    pad + 260, y1, 76, 23, TRUE );
	MoveWindow( GetDlgItem( hWnd, IDC_MTG_TRANS ),    pad + 344, y1 + 1, (cw > 344 ? cw - 344 : 84), 20, TRUE );

	INT y2 = y1 + 30;
	INT btnW = (cw - 12) / 3;
	if( btnW < 70 )	btnW = 70;
	MoveWindow( GetDlgItem( hWnd, IDC_MTG_OVERWRITE ), pad,                y2, btnW, 30, TRUE );
	MoveWindow( GetDlgItem( hWnd, IDC_MTG_INSERT ),    pad + btnW + 6,     y2, btnW, 30, TRUE );
	MoveWindow( GetDlgItem( hWnd, IDC_MTG_CANCEL ),    pad + (btnW + 6)*2, y2, btnW, 30, TRUE );

	INT y3 = y2 + 36;
	MoveWindow( GetDlgItem( hWnd, IDC_MTG_HINT ), pad, y3, cw, 20, TRUE );
}
//-------------------------------------------------------------------------------------------------

static VOID MontageListUpdateScroll( HWND hWnd )
{
	RECT rc;
	GetClientRect( hWnd, &rc );
	INT w = rc.right;
	INT h = rc.bottom;

	giCols = (w - 8) / 132;
	if( giCols < 2 )	giCols = 2;

	INT total = (INT)gvcFilteredIdx.size();
	INT rows  = (total + giCols - 1) / giCols;
	INT totalH = rows * MTG_CARD_H + 8;

	SCROLLINFO si;
	ZeroMemory( &si, sizeof(si) );
	si.cbSize = sizeof(si);
	si.fMask  = SIF_RANGE | SIF_PAGE | SIF_POS;
	si.nMin   = 0;
	si.nMax   = (totalH > h) ? (totalH - 1) : 0;
	si.nPage  = (UINT)h;
	if( giScrollPos > si.nMax - (INT)si.nPage + 1 )	giScrollPos = (si.nMax - (INT)si.nPage + 1);
	if( giScrollPos < 0 )	giScrollPos = 0;
	si.nPos   = giScrollPos;
	SetScrollInfo( hWnd, SB_VERT, &si, TRUE );
}
//-------------------------------------------------------------------------------------------------

static LRESULT CALLBACK MontageListProc( HWND hWnd, UINT msg, WPARAM wParam, LPARAM lParam )
{
	switch( msg )
	{
		case WM_SIZE:
			MontageListUpdateScroll( hWnd );
			return 0;

		case WM_VSCROLL:
		{
			SCROLLINFO si;
			ZeroMemory( &si, sizeof(si) );
			si.cbSize = sizeof(si);
			si.fMask  = SIF_ALL;
			GetScrollInfo( hWnd, SB_VERT, &si );
			INT pos = si.nPos;
			switch( LOWORD( wParam ) )
			{
				case SB_LINEUP:		pos -= 32;	break;
				case SB_LINEDOWN:	pos += 32;	break;
				case SB_PAGEUP:		pos -= (INT)si.nPage;	break;
				case SB_PAGEDOWN:	pos += (INT)si.nPage;	break;
				case SB_THUMBTRACK:	pos  = si.nTrackPos;	break;
			}
			INT maxPos = si.nMax - (INT)si.nPage + 1;
			if( maxPos < 0 )	maxPos = 0;
			if( pos < 0 )		pos = 0;
			if( pos > maxPos )	pos = maxPos;
			giScrollPos = pos;
			SetScrollPos( hWnd, SB_VERT, pos, TRUE );
			InvalidateRect( hWnd, NULL, TRUE );
			return 0;
		}

		case WM_MOUSEWHEEL:
		{
			INT delta = GET_WHEEL_DELTA_WPARAM( wParam );
			giScrollPos -= (delta / WHEEL_DELTA) * 48;
			MontageListUpdateScroll( hWnd );
			InvalidateRect( hWnd, NULL, TRUE );
			return 0;
		}

		case WM_LBUTTONDOWN:
		{
			SetFocus( ghMontageWnd );
			INT mx = GET_X_LPARAM( lParam );
			INT my = GET_Y_LPARAM( lParam ) + giScrollPos;
			RECT rc;
			GetClientRect( hWnd, &rc );
			INT cellW = (rc.right - 8) / giCols;
			if( cellW < 80 )	cellW = 80;
			INT c = (mx - 4) / cellW;
			INT r = (my - 4) / MTG_CARD_H;
			if( c >= 0 && c < giCols && r >= 0 )
			{
				INT idx = r * giCols + c;
				if( idx >= 0 && idx < (INT)gvcFilteredIdx.size() )
				{
					MontageStartPreview( gvcFilteredIdx[idx] );
				}
			}
			return 0;
		}

		case WM_PAINT:
		{
			PAINTSTRUCT ps;
			HDC hdc = BeginPaint( hWnd, &ps );
			RECT rc;
			GetClientRect( hWnd, &rc );

			HDC hMemDC = CreateCompatibleDC( hdc );
			HBITMAP hMemBmp = CreateCompatibleBitmap( hdc, rc.right, rc.bottom );
			HBITMAP hOldBmp = (HBITMAP)SelectObject( hMemDC, hMemBmp );

			FillRect( hMemDC, &rc, (HBRUSH)GetStockObject( WHITE_BRUSH ) );
			HFONT hOldFont = (HFONT)SelectObject( hMemDC, ghUiFont );
			SetBkMode( hMemDC, TRANSPARENT );

			if( gvcFilteredIdx.empty() )
			{
				RECT rcTxt = rc;
				rcTxt.top += 24;
				SetTextColor( hMemDC, RGB(120, 120, 120) );
				DrawText( hMemDC, TEXT("条件に合うパーツがありません。\n選択範囲やフィルタを調整してください。"),
					-1, &rcTxt, DT_CENTER | DT_WORDBREAK );
			}
			else
			{
				INT cellW = (rc.right - 8) / giCols;
				if( cellW < 80 )	cellW = 80;
				HDC hThumbDC = CreateCompatibleDC( hdc );

				for( size_t i = 0; i < gvcFilteredIdx.size(); i++ )
				{
					INT vecIdx = gvcFilteredIdx[i];
					MONTAGE_PART& part = gvcAllParts[vecIdx];
					INT c = (INT)i % giCols;
					INT r = (INT)i / giCols;
					INT x = 4 + c * cellW;
					INT y = 4 + r * MTG_CARD_H - giScrollPos;
					if( y + MTG_CARD_H < 0 || y > rc.bottom )	continue;
					if( !part.hThumbBmp )	part.hThumbBmp = MontageCreateThumbBitmap( part );

					RECT rcCard = { x + 3, y + 3, x + cellW - 3, y + MTG_CARD_H - 3 };
					BOOLEAN bSel = (vecIdx == giCurPartIdx) ? TRUE : FALSE;

					HBRUSH hBr = CreateSolidBrush( bSel ? RGB(225, 240, 255) : RGB(250, 250, 246) );
					HPEN   hPn = CreatePen( PS_SOLID, bSel ? 2 : 1, bSel ? RGB(0, 110, 220) : RGB(200, 200, 195) );
					HBRUSH hOldBr = (HBRUSH)SelectObject( hMemDC, hBr );
					HPEN   hOldPn = (HPEN)SelectObject( hMemDC, hPn );
					Rectangle( hMemDC, rcCard.left, rcCard.top, rcCard.right, rcCard.bottom );
					SelectObject( hMemDC, hOldPn );
					SelectObject( hMemDC, hOldBr );
					DeleteObject( hPn );
					DeleteObject( hBr );

					if( part.hThumbBmp )
					{
						HBITMAP hOldT = (HBITMAP)SelectObject( hThumbDC, part.hThumbBmp );
						INT tx = rcCard.left + ((rcCard.right - rcCard.left) - MTG_THUMB_W) / 2;
						INT ty = rcCard.top + 4;
						BitBlt( hMemDC, tx, ty, MTG_THUMB_W, MTG_THUMB_H, hThumbDC, 0, 0, SRCCOPY );
						SelectObject( hThumbDC, hOldT );
					}

					RECT rcName = { rcCard.left + 4, rcCard.top + MTG_THUMB_H + 6, rcCard.right - 4, rcCard.top + MTG_THUMB_H + 22 };
					SetTextColor( hMemDC, RGB(20, 20, 20) );
					DrawText( hMemDC, part.wsName.c_str(), -1, &rcName, DT_CENTER | DT_SINGLELINE | DT_END_ELLIPSIS );

					TCHAR atMeta[64];
					StringCchPrintf( atMeta, 64, TEXT("%dx%d [%s]%s"),
						part.iDotW, part.iLineH,
						gatDirShort[part.iDirection],
						part.bIsEyePair ? TEXT(" 両目") : TEXT("") );
					RECT rcMeta = { rcCard.left + 4, rcCard.top + MTG_THUMB_H + 22, rcCard.right - 4, rcCard.bottom - 2 };
					SetTextColor( hMemDC, part.bIsEyePair ? RGB(0, 95, 190) : RGB(100, 100, 100) );
					DrawText( hMemDC, atMeta, -1, &rcMeta, DT_CENTER | DT_SINGLELINE | DT_END_ELLIPSIS );
				}
				DeleteDC( hThumbDC );
			}

			SelectObject( hMemDC, hOldFont );
			BitBlt( hdc, 0, 0, rc.right, rc.bottom, hMemDC, 0, 0, SRCCOPY );
			SelectObject( hMemDC, hOldBmp );
			DeleteObject( hMemBmp );
			DeleteDC( hMemDC );

			EndPaint( hWnd, &ps );
			return 0;
		}
	}
	return DefWindowProc( hWnd, msg, wParam, lParam );
}
//-------------------------------------------------------------------------------------------------

static VOID DrawPreviewPiece( HDC hdc, const wstring& wsAA, INT originX, INT originY )
{
	vector<wstring> lines = SplitAALines( wsAA );
	for( size_t r = 0; r < lines.size(); r++ )
	{
		if( !lines[r].empty() )
		{
			TextOut( hdc, originX, originY + (INT)r * LINE_HEIGHT, lines[r].c_str(), (INT)lines[r].size() );
		}
	}
}
//-------------------------------------------------------------------------------------------------

static VOID DrawBoxOutline( HDC hdc, INT x1, INT y1, INT x2, INT y2, COLORREF color, INT style, INT width )
{
	HPEN hPen = CreatePen( style, width, color );
	HPEN hOld = (HPEN)SelectObject( hdc, hPen );
	HBRUSH hOldBr = (HBRUSH)SelectObject( hdc, GetStockObject( NULL_BRUSH ) );
	Rectangle( hdc, x1, y1, x2, y2 );
	SelectObject( hdc, hOldBr );
	SelectObject( hdc, hOld );
	DeleteObject( hPen );
}
//-------------------------------------------------------------------------------------------------

static LRESULT CALLBACK MontageViewProc( HWND hWnd, UINT msg, WPARAM wParam, LPARAM lParam )
{
	switch( msg )
	{
		case WM_LBUTTONDOWN:
			if( giCurPartIdx < 0 || giCurPartIdx >= (INT)gvcAllParts.size() )	return 0;
			SetFocus( hWnd );
			SetCapture( hWnd );
			gbPreviewDrag = TRUE;
			GetCursorPos( &gstDragStart );
			giDragOrigCX = gCurX;	giDragOrigCY = gCurY;
			giDragOrigLX = gLeftX;	giDragOrigLY = gLeftY;
			giDragOrigRX = gRightX;	giDragOrigRY = gRightY;
			return 0;

		case WM_MOUSEMOVE:
			if( gbPreviewDrag && giCurPartIdx >= 0 && giCurPartIdx < (INT)gvcAllParts.size() )
			{
				POINT pt;
				GetCursorPos( &pt );
				INT dxDot  = pt.x - gstDragStart.x;
				INT dyRaw  = pt.y - gstDragStart.y;
				INT dyLine = (dyRaw >= 0) ? ((dyRaw + LINE_HEIGHT / 2) / LINE_HEIGHT) : -((-dyRaw + LINE_HEIGHT / 2) / LINE_HEIGHT);

				const MONTAGE_PART& part = gvcAllParts[giCurPartIdx];
				if( part.bIsEyePair )
				{
					if( MTG_EYE_BOTH == giEyeTarget || MTG_EYE_LEFT == giEyeTarget )
					{
						gLeftX = giDragOrigLX + dxDot;	if( gLeftX < 0 ) gLeftX = 0;
						gLeftY = giDragOrigLY + dyLine;	if( gLeftY < 0 ) gLeftY = 0;
					}
					if( MTG_EYE_BOTH == giEyeTarget || MTG_EYE_RIGHT == giEyeTarget )
					{
						gRightX = giDragOrigRX + dxDot;	if( gRightX < 0 ) gRightX = 0;
						gRightY = giDragOrigRY + dyLine;if( gRightY < 0 ) gRightY = 0;
					}
				}
				else
				{
					gCurX = giDragOrigCX + dxDot;	if( gCurX < 0 ) gCurX = 0;
					gCurY = giDragOrigCY + dyLine;	if( gCurY < 0 ) gCurY = 0;
				}
				MontageUpdatePreviewWindow();
			}
			return 0;

		case WM_LBUTTONUP:
			if( gbPreviewDrag )
			{
				gbPreviewDrag = FALSE;
				ReleaseCapture();
			}
			return 0;

		case WM_CAPTURECHANGED:
			gbPreviewDrag = FALSE;
			return 0;

		case WM_KEYDOWN:
		{
			BOOLEAN bShift = (0x8000 & GetKeyState( VK_SHIFT ))   ? TRUE : FALSE;
			BOOLEAN bCtrl  = (0x8000 & GetKeyState( VK_CONTROL )) ? TRUE : FALSE;
			INT step = (bShift && bCtrl) ? 5 : (bShift ? 11 : 1);
			switch( wParam )
			{
				case VK_LEFT:	MontageMovePreviewByDelta( -step,  0 );	return 0;
				case VK_RIGHT:	MontageMovePreviewByDelta(  step,  0 );	return 0;
				case VK_UP:		MontageMovePreviewByDelta(  0,    -1 );	return 0;
				case VK_DOWN:	MontageMovePreviewByDelta(  0,     1 );	return 0;
				case VK_TAB:	MontageCycleEyeTarget();				return 0;
				case VK_RETURN:	MontageApplyToEditor( TRUE );			return 0;
				case VK_ESCAPE:	MontageClosePreview();					return 0;
			}
			break;
		}

		case WM_PAINT:
		{
			PAINTSTRUCT ps;
			HDC hdc = BeginPaint( hWnd, &ps );
			RECT rc;
			GetClientRect( hWnd, &rc );

			HBRUSH hBg = CreateSolidBrush( RGB(245, 252, 240) );
			FillRect( hdc, &rc, hBg );
			DeleteObject( hBg );

			if( giCurPartIdx >= 0 && giCurPartIdx < (INT)gvcAllParts.size() )
			{
				const MONTAGE_PART& part = gvcAllParts[giCurPartIdx];
				INT minX = 0, minY = 0, maxX = 0, maxY = 0;
				MontageGetPreviewBounds( part, &minX, &minY, &maxX, &maxY );

				HFONT hOldFont = (HFONT)SelectObject( hdc, ghAaFont );
				SetBkMode( hdc, TRANSPARENT );
				SetTextColor( hdc, RGB(0, 0, 0) );

				if( part.bIsEyePair )
				{
					INT lx = MTG_VIEW_MARGIN + (gLeftX  - minX);
					INT ly = MTG_VIEW_MARGIN + (gLeftY  - minY) * LINE_HEIGHT;
					INT rx = MTG_VIEW_MARGIN + (gRightX - minX);
					INT ry = MTG_VIEW_MARGIN + (gRightY - minY) * LINE_HEIGHT;

					DrawPreviewPiece( hdc, part.wsLeftAA,  lx, ly );
					DrawPreviewPiece( hdc, part.wsRightAA, rx, ry );

					if( MTG_EYE_BOTH == giEyeTarget )
					{
						DrawBoxOutline( hdc, 0, 0, rc.right, rc.bottom, RGB(0, 160, 70), PS_SOLID, 2 );
					}
					else if( MTG_EYE_LEFT == giEyeTarget )
					{
						DrawBoxOutline( hdc, rx - 2, ry - 2, rx + part.iRightW + 2, ry + part.iRightH * LINE_HEIGHT + 2, RGB(170, 170, 170), PS_DOT, 1 );
						DrawBoxOutline( hdc, lx - 2, ly - 2, lx + part.iLeftW + 2,  ly + part.iLeftH  * LINE_HEIGHT + 2, RGB(0, 110, 255),   PS_DASH, 1 );
					}
					else
					{
						DrawBoxOutline( hdc, lx - 2, ly - 2, lx + part.iLeftW + 2,  ly + part.iLeftH  * LINE_HEIGHT + 2, RGB(170, 170, 170), PS_DOT, 1 );
						DrawBoxOutline( hdc, rx - 2, ry - 2, rx + part.iRightW + 2, ry + part.iRightH * LINE_HEIGHT + 2, RGB(230, 40, 40),   PS_DASH, 1 );
					}
				}
				else
				{
					DrawPreviewPiece( hdc, part.wsAA, MTG_VIEW_MARGIN, MTG_VIEW_MARGIN );
					DrawBoxOutline( hdc, 0, 0, rc.right, rc.bottom, RGB(0, 160, 70), PS_SOLID, 2 );
				}
				SelectObject( hdc, hOldFont );
			}

			EndPaint( hWnd, &ps );
			return 0;
		}
	}
	return DefWindowProc( hWnd, msg, wParam, lParam );
}
//-------------------------------------------------------------------------------------------------

static LRESULT CALLBACK MontageRegProc( HWND hWnd, UINT msg, WPARAM wParam, LPARAM lParam )
{
	MREG_CTX* pCtx = (MREG_CTX*)GetWindowLongPtr( hWnd, GWLP_USERDATA );

	switch( msg )
	{
		case WM_CREATE:
		{
			LPCREATESTRUCT pcs = (LPCREATESTRUCT)lParam;
			pCtx = (MREG_CTX*)pcs->lpCreateParams;
			SetWindowLongPtr( hWnd, GWLP_USERDATA, (LONG_PTR)pCtx );

			auto addCtrl = [&]( LPCTSTR cls, LPCTSTR txt, DWORD sty, INT x, INT y, INT w, INT h, UINT id ) -> HWND {
				HWND c = CreateWindowEx( (0 == lstrcmp(cls, TEXT("EDIT"))) ? WS_EX_CLIENTEDGE : 0,
					cls, txt, WS_CHILD | WS_VISIBLE | sty, x, y, w, h, hWnd, (HMENU)(UINT_PTR)id, ghMtgInst, NULL );
				SendMessage( c, WM_SETFONT, (WPARAM)ghUiFont, FALSE );
				return c;
			};

			addCtrl( TEXT("STATIC"), TEXT("パーツ名:"), SS_LEFT | SS_CENTERIMAGE, 14, 14, 70, 22, 0 );
			addCtrl( TEXT("EDIT"), pCtx->atName, ES_AUTOHSCROLL | WS_TABSTOP, 88, 14, 210, 22, IDC_MREG_NAME );

			addCtrl( TEXT("STATIC"), TEXT("カテゴリ:"), SS_LEFT | SS_CENTERIMAGE, 14, 46, 70, 22, 0 );
			HWND hCat = addCtrl( TEXT("COMBOBOX"), TEXT(""), CBS_DROPDOWNLIST | WS_VSCROLL | WS_TABSTOP, 88, 46, 210, 200, IDC_MREG_CAT );
			INT initSel = 1;
			for( INT i = 1; i < MTG_TAB_COUNT; i++ )
			{
				ComboBox_AddString( hCat, gatCatNames[gTabToCat[i]] );
				if( gTabToCat[i] == pCtx->iCat )	initSel = i - 1;
			}
			ComboBox_SetCurSel( hCat, initSel );

			addCtrl( TEXT("STATIC"), TEXT("顔の向き:"), SS_LEFT | SS_CENTERIMAGE, 14, 78, 70, 22, 0 );
			HWND hDir = addCtrl( TEXT("COMBOBOX"), TEXT(""), CBS_DROPDOWNLIST | WS_VSCROLL | WS_TABSTOP, 88, 78, 210, 140, IDC_MREG_DIR );
			for( INT i = 1; i <= MTG_DIR_BACK; i++ )	ComboBox_AddString( hDir, gatDirNames[i] );
			ComboBox_SetCurSel( hDir, (pCtx->iDir >= 1 ? pCtx->iDir - 1 : 0) );

			addCtrl( TEXT("BUTTON"), TEXT("登録する"),   BS_DEFPUSHBUTTON | WS_TABSTOP, 134, 118, 80, 26, IDC_MREG_OK );
			addCtrl( TEXT("BUTTON"), TEXT("キャンセル"), BS_PUSHBUTTON | WS_TABSTOP,    218, 118, 80, 26, IDC_MREG_CANCEL );
			return 0;
		}

		case WM_COMMAND:
		{
			UINT id = LOWORD( wParam );
			if( IDC_MREG_OK == id && pCtx )
			{
				GetWindowText( GetDlgItem( hWnd, IDC_MREG_NAME ), pCtx->atName, MAX_STRING );
				INT c = (INT)ComboBox_GetCurSel( GetDlgItem( hWnd, IDC_MREG_CAT ) );
				INT d = (INT)ComboBox_GetCurSel( GetDlgItem( hWnd, IDC_MREG_DIR ) );
				pCtx->iCat = (c >= 0 && (c + 1) < MTG_TAB_COUNT) ? gTabToCat[c + 1] : MTG_CAT_EYES;
				pCtx->iDir = (d >= 0) ? (d + 1) : MTG_DIR_FRONT;
				pCtx->bAccepted = TRUE;
				pCtx->bDone     = TRUE;
				return 0;
			}
			else if( IDC_MREG_CANCEL == id && pCtx )
			{
				pCtx->bAccepted = FALSE;
				pCtx->bDone     = TRUE;
				return 0;
			}
			break;
		}

		case WM_CLOSE:
			if( pCtx )
			{
				pCtx->bAccepted = FALSE;
				pCtx->bDone     = TRUE;
			}
			return 0;
	}
	return DefWindowProc( hWnd, msg, wParam, lParam );
}
//-------------------------------------------------------------------------------------------------

/*!
	現在の選択範囲（矩形選択・通常選択・ブラシ抽出選択）からAA文字列を確保する
*/
static LPTSTR MontageExtractSelectionAlloc( VOID )
{
	if( gbExtract )
	{
		return DocExtractStringAlloc();
	}

	LPTSTR ptString = NULL;
	LPPOINT pstPos = NULL;
	DocSelectTextGetAlloc( D_UNI | gbSqSelect, (LPVOID*)(&ptString), (gbSqSelect & D_SQUARE) ? &pstPos : NULL );
	if( !ptString )	return NULL;

	if( !pstPos )	return ptString;

	//	矩形選択時は各行の左端最小ドットに合わせて左側パディングを付与する
	UINT_PTR cchSize = 0;
	StringCchLength( ptString, STRSAFE_MAX_CCH, &cchSize );
	if( 0 == cchSize )
	{
		FREE( ptString );
		FREE( pstPos );
		return NULL;
	}

	LONG dMin = pstPos[0].x;
	INT yLine = 0;
	for( UINT_PTR i = 0; i < cchSize; i++ )
	{
		if( CC_CR == ptString[i] && CC_LF == ptString[i + 1] )
		{
			if( dMin > pstPos[yLine].x )	dMin = pstPos[yLine].x;
			i++;
			yLine++;
		}
	}
	INT iLines = yLine;
	wstring wsOut;
	LPTSTR ptSpace = DocPaddingSpaceMake( pstPos[0].x - dMin );
	if( ptSpace )
	{
		wsOut += ptSpace;
		FREE( ptSpace );
	}

	yLine = 0;
	for( UINT_PTR i = 0; i < cchSize; i++ )
	{
		if( CC_CR == ptString[i] && CC_LF == ptString[i + 1] )
		{
			wsOut += CH_CRLFW;
			i++;
			yLine++;
			if( yLine < iLines )
			{
				ptSpace = DocPaddingSpaceMake( pstPos[yLine].x - dMin );
				if( ptSpace )
				{
					wsOut += ptSpace;
					FREE( ptSpace );
				}
			}
		}
		else if( CC_TAB != ptString[i] )
		{
			wsOut.push_back( ptString[i] );
		}
	}

	FREE( ptString );
	FREE( pstPos );

	size_t allocCh = wsOut.size() + 1;
	LPTSTR ptRes = (LPTSTR)malloc( allocCh * sizeof(TCHAR) );
	if( ptRes )	StringCchCopy( ptRes, allocCh, wsOut.c_str() );
	return ptRes;
}
//-------------------------------------------------------------------------------------------------

HRESULT MontageRegisterFromSelection( HWND hPrntWnd )
{
	LPTSTR ptSel = MontageExtractSelectionAlloc();
	if( !ptSel || 0 == lstrlen( ptSel ) )
	{
		FREE( ptSel );
		MessageBox( hPrntWnd, TEXT("登録する選択範囲がありません。\n矩形選択またはブラシ選択でパーツを選んでから実行してください。"),
			TEXT("AAモンタージュ"), MB_OK | MB_ICONINFORMATION );
		return S_FALSE;
	}

	wstring wsAA( ptSel );
	FREE( ptSel );

	MREG_CTX ctx;
	ZeroMemory( &ctx, sizeof(ctx) );
	StringCchCopy( ctx.atName, MAX_STRING, TEXT("新規パーツ") );
	ctx.iCat = MTG_CAT_EYES;
	ctx.iDir = MTG_DIR_FRONT;

	HWND hOwner = hPrntWnd ? hPrntWnd : ghPrntWnd;
	RECT rcOwn;
	GetWindowRect( hOwner, &rcOwn );
	INT w = 324, h = 190;
	INT x = rcOwn.left + ((rcOwn.right - rcOwn.left) - w) / 2;
	INT y = rcOwn.top  + ((rcOwn.bottom - rcOwn.top) - h) / 2;

	EnableWindow( hOwner, FALSE );
	if( ghMontageWnd && hOwner != ghMontageWnd )	EnableWindow( ghMontageWnd, FALSE );

	HWND hDlg = CreateWindowEx( WS_EX_DLGMODALFRAME, MONTAGEREG_CLASS, TEXT("AAモンタージュへ登録"),
		WS_POPUP | WS_CAPTION | WS_SYSMENU | WS_VISIBLE,
		x, y, w, h, hOwner, NULL, ghMtgInst, &ctx );

	SetFocus( GetDlgItem( hDlg, IDC_MREG_NAME ) );
	SendMessage( GetDlgItem( hDlg, IDC_MREG_NAME ), EM_SETSEL, 0, -1 );

	MSG msg;
	while( !ctx.bDone && GetMessage( &msg, NULL, 0, 0 ) > 0 )
	{
		if( WM_KEYDOWN == msg.message && (msg.hwnd == hDlg || IsChild( hDlg, msg.hwnd )) )
		{
			if( VK_RETURN == msg.wParam )
			{
				SendMessage( hDlg, WM_COMMAND, IDC_MREG_OK, 0 );
				continue;
			}
			else if( VK_ESCAPE == msg.wParam )
			{
				SendMessage( hDlg, WM_COMMAND, IDC_MREG_CANCEL, 0 );
				continue;
			}
		}
		if( !IsDialogMessage( hDlg, &msg ) )
		{
			TranslateMessage( &msg );
			DispatchMessage( &msg );
		}
	}

	DestroyWindow( hDlg );
	if( ghMontageWnd && hOwner != ghMontageWnd )	EnableWindow( ghMontageWnd, TRUE );
	EnableWindow( hOwner, TRUE );
	SetForegroundWindow( hOwner );

	if( !ctx.bAccepted )	return S_FALSE;

	if( 0 == lstrlen( ctx.atName ) )	StringCchCopy( ctx.atName, MAX_STRING, TEXT("無題パーツ") );

	CONST TCHAR* catFiles[] = {
		TEXT("other.ast"), TEXT("face.ast"), TEXT("eyes.ast"), TEXT("mouth.ast"),
		TEXT("nose.ast"), TEXT("hair.ast"), TEXT("body.ast"), TEXT("other.ast"),
		TEXT("manpu.ast"), TEXT("fukidashi.ast")
	};
	TCHAR atAstPath[MAX_PATH];
	StringCchCopy( atAstPath, MAX_PATH, gatPartsDir );
	PathAppend( atAstPath, catFiles[ctx.iCat] );

	TCHAR atEntry[4096];
	StringCchPrintf( atEntry, 4096, TEXT("\r\n[AA][%s|Cat:%s|Dir:%s]\r\n"),
		ctx.atName, gatCatNames[ctx.iCat], gatDirNames[ctx.iDir] );

	wstring wsBlock = wstring( atEntry ) + wsAA + TEXT("\r\n");
	LPSTR pcSjis = SjisEncodeAlloc( wsBlock.c_str() );
	if( pcSjis )
	{
		HANDLE hFile = CreateFile( atAstPath, FILE_APPEND_DATA, FILE_SHARE_READ, NULL, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL );
		if( INVALID_HANDLE_VALUE != hFile )
		{
			DWORD dwWrt = 0;
			WriteFile( hFile, pcSjis, (DWORD)strlen( pcSjis ), &dwWrt, NULL );
			CloseHandle( hFile );
		}
		FREE( pcSjis );
	}

	MontageLoadAllParts();
	if( ghMontageWnd )	MontageQueryParts();

	MessageBox( hOwner, TEXT("選択したパーツを MontageParts へ登録しました。"), TEXT("AAモンタージュ"), MB_OK | MB_ICONINFORMATION );
	return S_OK;
}
//-------------------------------------------------------------------------------------------------


/*!
	空間選択ドラッグ開始
*/
VOID MontageFreeSelBegin( INT xDot, INT yLine )
{
	gbFreeDragging   = TRUE;
	gbFreeRectActive = FALSE;
	gFreeStartX = gFreeEndX = (xDot < 0) ? 0 : xDot;
	gFreeStartY = gFreeEndY = (yLine < 0) ? 0 : yLine;
	gFreeRectW  = 0;
	gFreeRectH  = 0;
	InvalidateRect( ghViewWnd, NULL, TRUE );
}
//-------------------------------------------------------------------------------------------------

/*!
	空間選択ドラッグ移動
*/
VOID MontageFreeSelMove( INT xDot, INT yLine )
{
	if( !gbFreeDragging )	return;

	gFreeEndX = (xDot < 0) ? 0 : xDot;
	gFreeEndY = (yLine < 0) ? 0 : yLine;

	INT w = (gFreeEndX >= gFreeStartX) ? (gFreeEndX - gFreeStartX) : (gFreeStartX - gFreeEndX);
	INT h = ((gFreeEndY >= gFreeStartY) ? (gFreeEndY - gFreeStartY) : (gFreeStartY - gFreeEndY)) + 1;
	TCHAR atStat[SUB_STRING];
	StringCchPrintf( atStat, SUB_STRING, TEXT("空間選択 %ddot x %d行"), w, h );
	MainStatusBarSetText( SB_LAYER, atStat );

	InvalidateRect( ghViewWnd, NULL, TRUE );
}
//-------------------------------------------------------------------------------------------------

/*!
	空間選択終了（1回クリック＝専用テキスト入力窓、ドラッグ範囲選択＝AAモンタージュ自動起動）
*/
VOID MontageFreeSelEnd( INT xDot, INT yLine, HWND hViewWnd )
{
	if( !gbFreeDragging )
	{
		ReleaseCapture();
		return;
	}
	//	再入対策としてキャプチャ解放前にドラッグフラグを下ろす
	gbFreeDragging = FALSE;
	ReleaseCapture();

	if( xDot < 0 )	xDot = 0;
	if( yLine < 0 )	yLine = 0;

	INT dx = (xDot >= gFreeStartX) ? (xDot - gFreeStartX) : (gFreeStartX - xDot);
	INT dy = (yLine >= gFreeStartY) ? (yLine - gFreeStartY) : (gFreeStartY - yLine);

	if( dx < 6 && dy == 0 )
	{
		//	1回クリック：その空間座標にテキスト入力専用レイヤボックスを開く
		MontageFreeSelClear();
		MontageOpenTextLayer( gFreeStartX, gFreeStartY );
	}
	else
	{
		//	範囲選択：空間矩形を確定し、自動的にAAモンタージュを起動／サイズ連動候補を表示する
		INT x1 = (gFreeStartX < xDot) ? gFreeStartX : xDot;
		INT x2 = (gFreeStartX < xDot) ? xDot : gFreeStartX;
		INT y1 = (gFreeStartY < yLine) ? gFreeStartY : yLine;
		INT y2 = (gFreeStartY < yLine) ? yLine : gFreeStartY;

		gFreeRectX = x1;
		gFreeRectY = y1;
		gFreeRectW = (x2 - x1 < 12) ? 12 : (x2 - x1);
		gFreeRectH = (y2 - y1) + 1;
		gbFreeRectActive = TRUE;

		InvalidateRect( ghViewWnd, NULL, TRUE );
		MontageWindowCreate( ghMtgInst, ghPrntWnd );
	}
}
//-------------------------------------------------------------------------------------------------

/*!
	空間選択枠のクリア
*/
VOID MontageFreeSelClear( VOID )
{
	gbFreeDragging   = FALSE;
	gbFreeRectActive = FALSE;
	gFreeRectW = 0;
	gFreeRectH = 0;
	MainStatusBarSetText( SB_LAYER, TEXT("") );
	if( ghViewWnd )	InvalidateRect( ghViewWnd, NULL, TRUE );
	MontageNotifySelectionChanged();
}
//-------------------------------------------------------------------------------------------------

/*!
	確定済み空間選択矩形の取得
*/
BOOLEAN MontageGetFreeSelRect( PINT pxDot, PINT pyLine, PINT pwDot, PINT phLine )
{
	if( !gbFreeRectActive || gFreeRectW <= 0 || gFreeRectH <= 0 )	return FALSE;

	if( pxDot )		*pxDot  = gFreeRectX;
	if( pyLine )	*pyLine = gFreeRectY;
	if( pwDot )		*pwDot  = gFreeRectW;
	if( phLine )	*phLine = gFreeRectH;
	return TRUE;
}
//-------------------------------------------------------------------------------------------------

/*!
	編集ビューへの空間選択枠描画（ViewRedrawDo から呼び出される）
*/
VOID MontageDrawFreeRect( HDC hdc )
{
	if( !gbFreeDragging && !gbFreeRectActive )	return;

	INT x1, y1, wDot, hLine;
	if( gbFreeDragging )
	{
		x1    = (gFreeStartX < gFreeEndX) ? gFreeStartX : gFreeEndX;
		INT x2 = (gFreeStartX < gFreeEndX) ? gFreeEndX : gFreeStartX;
		y1    = (gFreeStartY < gFreeEndY) ? gFreeStartY : gFreeEndY;
		INT y2 = (gFreeStartY < gFreeEndY) ? gFreeEndY : gFreeStartY;
		wDot  = (x2 - x1 < 6) ? 6 : (x2 - x1);
		hLine = (y2 - y1) + 1;
	}
	else
	{
		x1    = gFreeRectX;
		y1    = gFreeRectY;
		wDot  = gFreeRectW;
		hLine = gFreeRectH;
	}

	RECT rcClient;
	GetClientRect( ghViewWnd, &rcClient );
	INT cx1 = LINENUM_WID + (x1 - gdHideXdot);
	INT cy1 = RULER_AREA  + (y1 - gdViewTopLine) * LINE_HEIGHT;
	INT cx2 = cx1 + wDot;
	INT cy2 = cy1 + hLine * LINE_HEIGHT;

	INT saved = SaveDC( hdc );
	IntersectClipRect( hdc, LINENUM_WID, RULER_AREA, rcClient.right, rcClient.bottom );

	HPEN hPen = CreatePen( gbFreeDragging ? PS_DASH : PS_SOLID, gbFreeDragging ? 1 : 2, RGB(0, 145, 225) );
	HPEN hOldPen = (HPEN)SelectObject( hdc, hPen );
	HBRUSH hOldBr = (HBRUSH)SelectObject( hdc, GetStockObject( NULL_BRUSH ) );
	Rectangle( hdc, cx1, cy1, cx2, cy2 );
	SelectObject( hdc, hOldBr );
	SelectObject( hdc, hOldPen );
	DeleteObject( hPen );

	//	サイズラベルを枠の直上（または上端なら内側）に描画
	TCHAR atLbl[64];
	StringCchPrintf( atLbl, 64, TEXT(" %ddot x %d行 "), wDot, hLine );
	HFONT hOldFnt = (HFONT)SelectObject( hdc, ghUiFont );
	SIZE szLbl = { 0, 0 };
	GetTextExtentPoint32( hdc, atLbl, lstrlen( atLbl ), &szLbl );
	INT ly = (cy1 - szLbl.cy - 4 >= RULER_AREA) ? (cy1 - szLbl.cy - 4) : (cy1 + 2);
	INT lx = (cx1 < LINENUM_WID + 2) ? (LINENUM_WID + 2) : cx1;
	RECT rcLbl = { lx, ly, lx + szLbl.cx + 4, ly + szLbl.cy + 2 };

	HBRUSH hBg = CreateSolidBrush( RGB(230, 246, 255) );
	FillRect( hdc, &rcLbl, hBg );
	DeleteObject( hBg );
	DrawBoxOutline( hdc, rcLbl.left, rcLbl.top, rcLbl.right, rcLbl.bottom, RGB(0, 145, 225), PS_SOLID, 1 );
	SetBkMode( hdc, TRANSPARENT );
	SetTextColor( hdc, RGB(0, 85, 150) );
	DrawText( hdc, atLbl, -1, &rcLbl, DT_CENTER | DT_VCENTER | DT_SINGLELINE );

	SelectObject( hdc, hOldFnt );
	RestoreDC( hdc, saved );
}
//-------------------------------------------------------------------------------------------------

static VOID MontageGetFrameOffset( DWORD dwStyle, DWORD dwExStyle, PINT pFrmX, PINT pFrmY )
{
	RECT rcAdj = { 0, 0, 100, 100 };
	AdjustWindowRectEx( &rcAdj, dwStyle, FALSE, dwExStyle );
	if( pFrmX )	*pFrmX = -rcAdj.left;
	if( pFrmY )	*pFrmY = -rcAdj.top;
}
//-------------------------------------------------------------------------------------------------

static VOID MontageUpdateFreeTextPos( VOID )
{
	if( !ghFreeTextWnd )	return;

	INT frmX = 0, frmY = 0;
	MontageGetFrameOffset( WS_POPUP | WS_THICKFRAME, WS_EX_TOOLWINDOW | WS_EX_LAYERED, &frmX, &frmY );

	RECT vwRect;
	GetWindowRect( ghViewWnd, &vwRect );
	INT scrX = (vwRect.left + LINENUM_WID) + (gTextDocX - gdHideXdot) - frmX - FTXT_PAD;
	INT scrY = (vwRect.top  + RULER_AREA)  + ((gTextDocY - gdViewTopLine) * LINE_HEIGHT) - FTXT_BAR_H - frmY - FTXT_PAD;

	SetWindowPos( ghFreeTextWnd, HWND_TOP, scrX, scrY, 0, 0, SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW );

	TCHAR atStat[SUB_STRING];
	StringCchPrintf( atStat, SUB_STRING, TEXT("文字入力レイヤ X=%d[dot] L=%d[line]"), gTextDocX, gTextDocY + 1 );
	MainStatusBarSetText( SB_LAYER, atStat );
}
//-------------------------------------------------------------------------------------------------

static VOID MontageOpenTextLayer( INT docX, INT docLine )
{
	gbFreeTextHiddenByMin = FALSE;
	gTextDocX = (docX < 0) ? 0 : docX;
	gTextDocY = (docLine < 0) ? 0 : docLine;

	if( !ghFreeTextWnd )
	{
		ghFreeTextWnd = CreateWindowEx(
			WS_EX_TOOLWINDOW | WS_EX_LAYERED,
			MONTAGETEXT_CLASS,
			TEXT("空間テキスト入力"),
			WS_POPUP | WS_THICKFRAME,
			0, 0, 320, 148,
			ghPrntWnd, NULL, ghMtgInst, NULL );
		SetLayeredWindowAttributes( ghFreeTextWnd, 0, 236, LWA_ALPHA );
	}
	else
	{
		SetWindowText( ghFreeEditWnd, TEXT("") );
	}

	MontageUpdateFreeTextPos();
	SetForegroundWindow( ghFreeTextWnd );
	SetFocus( ghFreeEditWnd );
}
//-------------------------------------------------------------------------------------------------

static HRESULT MontageApplyFreeText( BOOLEAN bOverwrite )
{
	if( !ghFreeTextWnd || !ghFreeEditWnd )	return E_FAIL;

	INT len = GetWindowTextLength( ghFreeEditWnd );
	if( len <= 0 )
	{
		ShowWindow( ghFreeTextWnd, SW_HIDE );
		MainStatusBarSetText( SB_LAYER, TEXT("") );
		SetFocus( ghViewWnd );
		return S_FALSE;
	}

	LPTSTR ptText = (LPTSTR)malloc( (size_t)(len + 2) * sizeof(TCHAR) );
	if( !ptText )	return E_OUTOFMEMORY;
	ZeroMemory( ptText, (size_t)(len + 2) * sizeof(TCHAR) );
	GetWindowText( ghFreeEditWnd, ptText, len + 1 );

	wstring wsText( ptText );
	FREE( ptText );

	//	既存の LayerBox 不可視インスタンスで正確な位置・空白補完・透過合成を行う
	ViewSelPageAll( -1 );
	HWND hLyr = LayerBoxVisibalise( ghMtgInst, TEXT(" "), 0x10 );
	if( !hLyr )	return E_FAIL;

	UINT cmd = bOverwrite ? IDM_LYB_OVERRIDE : IDM_LYB_INSERT;

	RECT vwRect;
	GetWindowRect( ghViewWnd, &vwRect );
	LONG scrX = (vwRect.left + LINENUM_WID) + (gTextDocX - gdHideXdot);
	LONG scrY = (vwRect.top  + RULER_AREA)  + ((gTextDocY - gdViewTopLine) * LINE_HEIGHT);

	LayerStringReplace( hLyr, (LPTSTR)wsText.c_str() );
	LayerTransparentToggle( hLyr, gbTextTrans ? 1 : 0 );
	LayerBoxPositionChange( hLyr, scrX, scrY );

	INT iX = 0, iY = 0;
	LayerContentsImportable( hLyr, cmd, &iX, &iY, D_INVISI );
	DestroyWindow( hLyr );

	ViewRedrawSetLine( -1 );
	DocPageInfoRenew( -1, 1 );

	SetWindowText( ghFreeEditWnd, TEXT("") );
	ShowWindow( ghFreeTextWnd, SW_HIDE );
	MainStatusBarSetText( SB_LAYER, TEXT("") );
	SetFocus( ghViewWnd );

	return S_OK;
}
//-------------------------------------------------------------------------------------------------

static LRESULT CALLBACK MontageTextEditProc( HWND hWnd, UINT msg, WPARAM wParam, LPARAM lParam )
{
	switch( msg )
	{
		case WM_KEYDOWN:
		case WM_SYSKEYDOWN:
		{
			BOOLEAN bCtrl  = (0x8000 & GetKeyState( VK_CONTROL )) ? TRUE : FALSE;
			BOOLEAN bShift = (0x8000 & GetKeyState( VK_SHIFT ))   ? TRUE : FALSE;
			BOOLEAN bAlt   = (0x8000 & GetKeyState( VK_MENU ))    ? TRUE : FALSE;

			if( VK_RETURN == wParam && bCtrl )
			{
				MontageApplyFreeText( TRUE );
				return 0;
			}
			if( VK_ESCAPE == wParam )
			{
				ShowWindow( ghFreeTextWnd, SW_HIDE );
				MainStatusBarSetText( SB_LAYER, TEXT("") );
				SetFocus( ghViewWnd );
				return 0;
			}
			if( bAlt )
			{
				INT step = bShift ? 11 : 1;
				switch( wParam )
				{
					case VK_LEFT:	gTextDocX = (gTextDocX > step) ? (gTextDocX - step) : 0; MontageUpdateFreeTextPos(); return 0;
					case VK_RIGHT:	gTextDocX += step; MontageUpdateFreeTextPos(); return 0;
					case VK_UP:		gTextDocY = (gTextDocY > 0) ? (gTextDocY - 1) : 0; MontageUpdateFreeTextPos(); return 0;
					case VK_DOWN:	gTextDocY += 1; MontageUpdateFreeTextPos(); return 0;
				}
			}
			break;
		}
	}
	return CallWindowProc( gpfOrigFreeEdit, hWnd, msg, wParam, lParam );
}
//-------------------------------------------------------------------------------------------------

static LRESULT CALLBACK MontageTextProc( HWND hWnd, UINT msg, WPARAM wParam, LPARAM lParam )
{
	switch( msg )
	{
		case WM_CREATE:
		{
			auto addBtn = [&]( LPCTSTR cls, LPCTSTR txt, DWORD sty, UINT id ) -> HWND {
				HWND c = CreateWindowEx( 0, cls, txt, WS_CHILD | WS_VISIBLE | sty,
					0, 0, 10, 10, hWnd, (HMENU)(UINT_PTR)id, ghMtgInst, NULL );
				SendMessage( c, WM_SETFONT, (WPARAM)ghUiFont, FALSE );
				return c;
			};

			addBtn( TEXT("BUTTON"), TEXT("上書き(Ctrl+Enter)"), BS_PUSHBUTTON, IDC_FTXT_OVER );
			addBtn( TEXT("BUTTON"), TEXT("挿入"),               BS_PUSHBUTTON, IDC_FTXT_INS );
			HWND hChk = addBtn( TEXT("BUTTON"), TEXT("透過"),   BS_AUTOCHECKBOX, IDC_FTXT_TRANS );
			Button_SetCheck( hChk, gbTextTrans ? BST_CHECKED : BST_UNCHECKED );
			addBtn( TEXT("BUTTON"), TEXT("×"),                 BS_PUSHBUTTON, IDC_FTXT_CLOSE );

			ghFreeEditWnd = CreateWindowEx( 0, TEXT("EDIT"), TEXT(""),
				WS_CHILD | WS_VISIBLE | WS_BORDER | WS_VSCROLL | ES_MULTILINE | ES_WANTRETURN | ES_AUTOHSCROLL | ES_AUTOVSCROLL,
				0, 0, 100, 100, hWnd, (HMENU)(UINT_PTR)IDC_FTXT_EDIT, ghMtgInst, NULL );
			SendMessage( ghFreeEditWnd, WM_SETFONT, (WPARAM)ghAaFont, FALSE );
			SendMessage( ghFreeEditWnd, EM_SETMARGINS, EC_LEFTMARGIN | EC_RIGHTMARGIN, MAKELPARAM( 0, 0 ) );
			gpfOrigFreeEdit = (WNDPROC)SetWindowLongPtr( ghFreeEditWnd, GWLP_WNDPROC, (LONG_PTR)MontageTextEditProc );
			return 0;
		}

		case WM_SIZE:
		{
			RECT rc;
			GetClientRect( hWnd, &rc );
			INT w = rc.right;
			INT h = rc.bottom;
			MoveWindow( GetDlgItem( hWnd, IDC_FTXT_OVER ),  2, 2, 114, 22, TRUE );
			MoveWindow( GetDlgItem( hWnd, IDC_FTXT_INS ),   118, 2, 46, 22, TRUE );
			MoveWindow( GetDlgItem( hWnd, IDC_FTXT_TRANS ), 168, 3, 50, 20, TRUE );
			INT closeX = (w > 26) ? (w - 24) : 220;
			MoveWindow( GetDlgItem( hWnd, IDC_FTXT_CLOSE ), closeX, 2, 22, 22, TRUE );

			INT editW = (w > FTXT_PAD * 2) ? (w - FTXT_PAD * 2) : 40;
			INT editH = (h > FTXT_BAR_H + FTXT_PAD * 2) ? (h - FTXT_BAR_H - FTXT_PAD * 2) : 30;
			MoveWindow( ghFreeEditWnd, FTXT_PAD, FTXT_BAR_H + FTXT_PAD, editW, editH, TRUE );
			return 0;
		}

		case WM_LBUTTONDOWN:
		{
			INT my = GET_Y_LPARAM( lParam );
			if( my <= FTXT_BAR_H )
			{
				gbTextDrag = TRUE;
				GetCursorPos( &gstTextDragStart );
				giTextDragOrigX = gTextDocX;
				giTextDragOrigY = gTextDocY;
				SetCapture( hWnd );
			}
			return 0;
		}

		case WM_MOUSEMOVE:
			if( gbTextDrag )
			{
				POINT pt;
				GetCursorPos( &pt );
				INT dx = pt.x - gstTextDragStart.x;
				INT dyRaw = pt.y - gstTextDragStart.y;
				INT dyLine = (dyRaw >= 0) ? ((dyRaw + LINE_HEIGHT / 2) / LINE_HEIGHT) : -((-dyRaw + LINE_HEIGHT / 2) / LINE_HEIGHT);
				gTextDocX = (giTextDragOrigX + dx < 0) ? 0 : (giTextDragOrigX + dx);
				gTextDocY = (giTextDragOrigY + dyLine < 0) ? 0 : (giTextDragOrigY + dyLine);
				MontageUpdateFreeTextPos();
			}
			return 0;

		case WM_LBUTTONUP:
			if( gbTextDrag )
			{
				gbTextDrag = FALSE;
				ReleaseCapture();
			}
			return 0;

		case WM_CAPTURECHANGED:
			gbTextDrag = FALSE;
			return 0;

		case WM_COMMAND:
		{
			UINT id = LOWORD( wParam );
			if( IDC_FTXT_OVER == id )		{ MontageApplyFreeText( TRUE ); return 0; }
			else if( IDC_FTXT_INS == id )	{ MontageApplyFreeText( FALSE ); return 0; }
			else if( IDC_FTXT_TRANS == id )
			{
				gbTextTrans = (BST_CHECKED == Button_GetCheck( GetDlgItem( hWnd, IDC_FTXT_TRANS ) )) ? TRUE : FALSE;
				SetFocus( ghFreeEditWnd );
				return 0;
			}
			else if( IDC_FTXT_CLOSE == id )
			{
				ShowWindow( hWnd, SW_HIDE );
				MainStatusBarSetText( SB_LAYER, TEXT("") );
				SetFocus( ghViewWnd );
				return 0;
			}
			break;
		}

		case WM_CLOSE:
			gbFreeTextHiddenByMin = FALSE;
			ShowWindow( hWnd, SW_HIDE );
			MainStatusBarSetText( SB_LAYER, TEXT("") );
			return 0;

		case WM_DESTROY:
			gbFreeTextHiddenByMin = FALSE;
			ghFreeTextWnd   = NULL;
			ghFreeEditWnd   = NULL;
			gpfOrigFreeEdit = NULL;
			return 0;
	}
	return DefWindowProc( hWnd, msg, wParam, lParam );
}
//-------------------------------------------------------------------------------------------------
