/*! @file
	@brief 選択範囲の面倒みます
	このファイルは DocSelect.cpp です。
	@author	SikigamiHNQ
	@date	2011/04/27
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

extern FILES_ITR	gitFileIt;	//	今見てるファイルの本体・イテレータを構造体と見なす
extern INT		gixFocusPage;	//	注目中のページ・とりあえず０・０インデックス

extern  UINT	gbUniPad;		//	パディングにユニコードをつかって、ドットを見せないようにする
extern  UINT	gbCrLfCode;		//	改行コード：０したらば・非０ＹＹ 

static INT		gdSelByte;		//!<	選択範囲のバイト数
//-------------------------------------------------------------------------------------------------


INT		DocLetterSelStateToggle( INT, INT, INT );
VOID	DocSelectedByteStatus( VOID );
//-------------------------------------------------------------------------------------------------

/*!
	選択範囲がある開始行と終了行を登録
	@param[in]	dTop	選択範囲開始行
	@param[in]	dBottom	選択範囲終了行
	@return		HRESULT	終了状態コード
*/
HRESULT DocSelRangeSet( INT dTop, INT dBottom )
{
	TRACE( TEXT(" 選択レンジセット[%d - %d]"), dTop, dBottom );

	(*gitFileIt).vcCont.at( gixFocusPage ).dSelLineTop    = dTop;
	(*gitFileIt).vcCont.at( gixFocusPage ).dSelLineBottom = dBottom;

	return S_OK;
}
//-------------------------------------------------------------------------------------------------

/*!
	選択範囲がある開始行と終了行を取得
	@param[in]	pdTop	選択範囲開始行いれるバッファえのぽうんた
	@param[in]	pdBtm	選択範囲終了行いれるバッファえのぽいんた
	@return		HRESULT	終了状態コード
*/
HRESULT DocSelRangeGet( PINT pdTop, PINT pdBtm )
{
	if( pdTop ){	*pdTop = (*gitFileIt).vcCont.at( gixFocusPage ).dSelLineTop;	}
	if( pdBtm ){	*pdBtm = (*gitFileIt).vcCont.at( gixFocusPage ).dSelLineBottom;	}

	return S_OK;
}
//-------------------------------------------------------------------------------------------------

/*!
	選択範囲を探して数値を再設定する
	@param[in]	pdTop	選択範囲開始行いれるバッファえのぽうんた・NULL可
	@param[in]	pdBtm	選択範囲終了行いれるバッファえのぽいんた・NULL可
	@return		HRESULT	終了状態コード
*/
HRESULT DocSelRangeReset( PINT pdTop, PINT pdBtm )
{
	INT	iTop, iEnd, iLine;
	LINE_ITR	itLine, itLnEnd;
	LETR_ITR	itLtr;

	itLine = (*gitFileIt).vcCont.at( gixFocusPage ).ltPage.begin();
	itLnEnd = (*gitFileIt).vcCont.at( gixFocusPage ).ltPage.end();

	iTop = -1;	iEnd = -1;
	for( iLine = 0; itLnEnd != itLine; itLine++, iLine++ )
	{
		for( itLtr = itLine->vcLine.begin(); itLine->vcLine.end() != itLtr; itLtr++ )
		{
			if( CT_SELECT & itLtr->mzStyle )
			{
				if( 0 > iTop )	iTop = iLine;
				iEnd = iLine;

				break;	//	一個でもヒットすれば関係ない
			}
		}
	}

	(*gitFileIt).vcCont.at( gixFocusPage ).dSelLineTop    = iTop;
	(*gitFileIt).vcCont.at( gixFocusPage ).dSelLineBottom = iEnd;

	if( pdTop ){	*pdTop = iTop;	}
	if( pdBtm ){	*pdBtm = iEnd;	}

	return S_OK;
}
//-------------------------------------------------------------------------------------------------

/*!
	選択バイト数を指定した値に書き直す・多分クルヤー用
	@param[in]	iBytes	新しい値
*/
VOID DocSelByteSet( INT iBytes )
{
	gdSelByte = iBytes;
}
//-------------------------------------------------------------------------------------------------

/*!
	示されたドット位置の直後の文字の選択状態の確認
	@param[in]	nowDot	対象のドット位置
	@param[in]	rdLine	対象の行番号・ドキュメントの０インデックス
	@return		非０選択状態　０選択してない
*/
UINT DocLetterSelStateGet( INT nowDot, INT rdLine )
{
	UINT	dStyle;
	INT		iLetter;
	INT_PTR	iLines, iLength;

	LINE_ITR	itLine;

	iLines = DocNowFilePageLineCount( );
	if( iLines <= rdLine )	return 0;

	iLetter = DocLetterPosGetAdjust( &nowDot, rdLine, 0 );	//	今の文字位置を確認

	//	直後の文字を確認
	itLine = (*gitFileIt).vcCont.at( gixFocusPage ).ltPage.begin();
	std::advance( itLine, rdLine );
	if( (*gitFileIt).vcCont.at( gixFocusPage ).ltPage.end() == itLine ){	return 0;	}

	iLength = itLine->vcLine.size();
	if( iLength <= iLetter )	return 0;

	//	フラグ操作
	dStyle  = itLine->vcLine.at( iLetter ).mzStyle;

	if( dStyle & CT_SELECT )	return 1;

	return 0;
}
//-------------------------------------------------------------------------------------------------

/*!
	示されたドット位置の直後の文字の選択状態をON/OFFして、該当文字の幅を返す・単独では呼ばれない？
	@param[in]	nowDot	対象のドット位置
	@param[in]	rdLine	対象の行番号・ドキュメントの０インデックス
	@param[in]	dForce	０斗愚留　＋選択状態　ー選択解除
	@return		該当文字のドット数
*/
INT DocLetterSelStateToggle( INT nowDot, INT rdLine, INT dForce )
{
	UINT	dStyle, maeSty;
	INT		dLtrDot = 0, iLetter, dByte;
	INT_PTR	iLines, iLength;

	LINE_ITR	itLine;

	iLines = DocNowFilePageLineCount( );
	if( iLines <= rdLine )	return 0;

	iLetter = DocLetterPosGetAdjust( &nowDot, rdLine, 0 );	//	今の文字位置を確認

	//	直後の文字の幅を確認
	itLine = (*gitFileIt).vcCont.at( gixFocusPage ).ltPage.begin();
	std::advance( itLine, rdLine );
	if( (*gitFileIt).vcCont.at( gixFocusPage ).ltPage.end() == itLine ){	return 0;	}

	iLength = itLine->vcLine.size();
	if( iLength <= iLetter )	return 0;

	dLtrDot = itLine->vcLine.at( iLetter ).rdWidth;
	dByte   = itLine->vcLine.at( iLetter ).mzByte;


	//	フラグ操作
	dStyle  = itLine->vcLine.at( iLetter ).mzStyle;
	maeSty = dStyle;
	if( 0 == dForce ){		dStyle ^=  CT_SELECT;	}
	else if( 0 < dForce ){	dStyle |=  CT_SELECT;	}
	else if( 0 > dForce ){	dStyle &= ~CT_SELECT;	}
	itLine->vcLine.at( iLetter ).mzStyle = dStyle;

	TRACE( TEXT("L[%d] D[%d] B[%d] f[0x%X]"), rdLine, dLtrDot, dByte, dStyle );

	if( maeSty != dStyle )	//	フラグ操作されてたら
	{
		if( CT_SELECT & dStyle )	gdSelByte += dByte;
		else						gdSelByte -= dByte;

		if( 0 >  gdSelByte )	gdSelByte = 0;
		//	０未満になったら本当はおかしい
	}

	return dLtrDot;	//	ドット数戻してＯＫ
}
//-------------------------------------------------------------------------------------------------

/*!
	指定された行の始点終点ドット位置の区間の文字の選択状態をON/OFFする
	@param[in]	dBgnDot	開始ドット位置・マイナスなら０
	@param[in]	dEndDot	終了ドット位置・マイナスなら行末端
	@param[in]	rdLine	対象の行番号・ドキュメントの０インデックス
	@param[in]	dForce	０斗愚留　＋選択状態　ー選択解除
	@return		該当文字のドット数
*/
INT DocRangeSelStateToggle( INT dBgnDot, INT dEndDot, INT rdLine, INT dForce )
{
	UINT_PTR	iLines;
	INT	dLtrDot = 0, dMaxDots, dDot;
	RECT	rect;

	iLines = DocNowFilePageLineCount( );
	if( (INT)iLines <=  rdLine )	return 0;

	dMaxDots = DocLineParamGet( rdLine, NULL, NULL );
	//	範囲調整
	if( 0 > dBgnDot )	dBgnDot = 0;
	if( 0 > dEndDot )	dEndDot = dMaxDots;

	for( dDot = dBgnDot; dEndDot > dDot;  )
	{
		dDot += DocLetterSelStateToggle( dDot, rdLine, dForce );
	}
//操作済のアレの計算がヘン・フラグの兼ね合いとか
	dLtrDot = dDot - dBgnDot;

	rect.left   = dBgnDot;
	rect.top    = rdLine * LINE_HEIGHT;
	rect.right  = dEndDot;
	rect.bottom = rect.top + LINE_HEIGHT;

//	ViewRedrawSetLine( rdLine );
	ViewRedrawSetRect( &rect );

	DocSelectedByteStatus(  );

	return dLtrDot;	//	ドット数戻してＯＫ
}
//-------------------------------------------------------------------------------------------------

/*!
	指定された行の改行の選択状態をON/OFFする
	@param[in]	rdLine	対象の行番号・ドキュメントの０インデックス
	@param[in]	dForce	０斗愚留　＋選択状態　ー選択解除
	@return		HRESULT	終了状態コード
*/
HRESULT DocReturnSelStateToggle( INT rdLine, INT dForce )
{
	UINT_PTR	iLines;
	UINT		dStyle, maeSty;
	INT			iLnDot, dByte;
	RECT		rect;

	LINE_ITR	itLine;

	iLines = DocNowFilePageLineCount( );
	if( (INT)iLines <=  rdLine )	return E_OUTOFMEMORY;

	iLnDot = DocLineParamGet( rdLine, NULL, NULL );
	//	フラグ操作
	itLine = (*gitFileIt).vcCont.at( gixFocusPage ).ltPage.begin();
	std::advance( itLine, rdLine );

	dStyle = itLine->dStyle;
	maeSty = dStyle;
	if( 0 == dForce ){		dStyle ^=  CT_SELRTN;	}
	else if( 0 < dForce ){	dStyle |=  CT_SELRTN;	}
	else if( 0 > dForce ){	dStyle &= ~CT_SELRTN;	}
	itLine->dStyle = dStyle;
	if( maeSty != dStyle )	//	フラグ操作されてたら
	{
		if( gbCrLfCode )	dByte = YY2_CRLF;
		else				dByte = STRB_CRLF;

		if( CT_SELRTN & dStyle )	gdSelByte += dByte;
		else						gdSelByte -= dByte;

		if( 0 >  gdSelByte )	gdSelByte = 0;
		//	０未満になったら本当はおかしい

		DocSelectedByteStatus(  );
	}

	rect.left   = iLnDot;
	rect.top    = rdLine * LINE_HEIGHT;
	rect.right  = iLnDot + 20;	//	たぶんこれくらい
	rect.bottom = rect.top + LINE_HEIGHT;

//	ViewRedrawSetLine( rdLine );
	ViewRedrawSetRect( &rect );

	return S_OK;
}
//-------------------------------------------------------------------------------------------------

/*!
	ページ全体の選択状態をON/OFFする
	@param[in]	dForce	０无　＋選択状態　ー選択解除
	@return		全体文字数
*/
INT DocPageSelStateToggle( INT dForce )
{
	UINT_PTR	iLines, ln, iLetters, mz;
	UINT		dStyle;
	INT			iTotal, iDot, iWid;
	RECT		inRect;

	LINE_ITR	itLine;

	if( 0 == dForce )	return 0;	//	０なら処理しない

	if( 0 > gixFocusPage )	return 0;	//	特殊な状況下では処理しない

	iTotal = 0;

	iLines = DocNowFilePageLineCount( );

	itLine = (*gitFileIt).vcCont.at( gixFocusPage ).ltPage.begin();
	for( ln = 0; iLines > ln; ln++, itLine++ )
	{
		iDot = 0;	//	そこまでのドット数をため込む
		inRect.top    = ln * LINE_HEIGHT;
		inRect.bottom = inRect.top + LINE_HEIGHT;

		iLetters = itLine->vcLine.size( );	//	この行の文字数確認して

		//	壱文字ずつ、全部をチェキっていく
		for( mz = 0; iLetters > mz; mz++ )
		{
			//	直前の状態
			dStyle = itLine->vcLine.at( mz ).mzStyle;
			iWid   = itLine->vcLine.at( mz ).rdWidth;

			inRect.left  = iDot;
			inRect.right = iDot + iWid;

			if( 0 < dForce )
			{
				itLine->vcLine.at( mz ).mzStyle |=  CT_SELECT;
				if( !(dStyle & CT_SELECT) ){	ViewRedrawSetRect( &inRect );	}
			}
			else
			{
				itLine->vcLine.at( mz ).mzStyle &= ~CT_SELECT;
				if( dStyle & CT_SELECT ){	ViewRedrawSetRect( &inRect );	}
			}

			iDot += iWid;
			iTotal++;
		}

		//	壱行終わったら末尾状況確認。改行・本文末端に改行はない・選択のときのみ
		dStyle = itLine->dStyle;
		inRect.left  = iDot;
		inRect.right = iDot + 20;	//	改行描画エリア・大体これくらい
		if( 0 < dForce )
		{
			if( iLines > ln+1 )
			{
				itLine->dStyle |=  CT_SELRTN;
				if( !(dStyle & CT_SELRTN) ){	ViewRedrawSetRect( &inRect );	}
			}
		}
		else
		{
			itLine->dStyle &=  ~CT_SELRTN;
			if( dStyle & CT_SELRTN ){	ViewRedrawSetRect( &inRect );	}
		}
	}


	if( 0 < dForce )	//	頁全体のバイト数そのものか、非選択なので０
	{
		DocSelRangeSet(  0, iLines - 1 );
		DocPageParamGet( NULL, &gdSelByte );
	}
	else
	{
		DocSelRangeSet( -1, -1 );
		gdSelByte = 0;
	}
	DocSelectedByteStatus(  );

//	ViewRedrawSetLine( -1 );	//	画面表示更新

	return iTotal;
}
//-------------------------------------------------------------------------------------------------

/*!
	選択されてるバイト数をステータスバーに表示
*/
VOID DocSelectedByteStatus( VOID )
{
	TCHAR	atBuffer[MIN_STRING];
	
	if( gdSelByte )
	{
		StringCchPrintf( atBuffer, MIN_STRING, TEXT("SEL %d Bytes"), gdSelByte );
		MainStatusBarSetText( SB_SELBYTE, atBuffer );
	}
	else
	{
		MainStatusBarSetText( SB_SELBYTE, TEXT("") );
	}

	return;
}
//-------------------------------------------------------------------------------------------------

/*!
	選択されているところを全削除しちゃう
	@param[in]	pdDot	キャレットドット位置・書き換える必要がある
	@param[in]	pdLine	行番号・書き換える必要がある
	@param[in]	bSqSel	矩形選択してるのかどうか・D_SQUARE
	@param[in]	bFirst	アンドゥ用・これが最初のアクションか
	@return	非０改行あった　０壱行のみ
*/
INT DocSelectedDelete( PINT pdDot, PINT pdLine, UINT bSqSel, BOOLEAN bFirst )
{
	UINT_PTR	iMozis;
//	UINT_PTR	iLines;
	INT			i, j, dBeginX = 0, dBeginY = 0, cbSize;
	INT			iLct, k, bCrLf;
	LPTSTR		ptText;
	LPPOINT		pstPt;

	LETR_ITR	itLtr, itEnd, itHead, itTail;
	LINE_ITR	itLine;

#ifdef DO_TRY_CATCH
	try{
#endif

	bSqSel &= D_SQUARE;	//	矩形ビットだけ残す

	//	ページ全体の行数
//	iLines = DocNowFilePageLineCount( );
	i = (*gitFileIt).vcCont.at( gixFocusPage ).dSelLineTop;
	j = (*gitFileIt).vcCont.at( gixFocusPage ).dSelLineBottom;
	TRACE( TEXT("範囲削除[T%d - B%d]"), i, j );
	if( 0 > i ){	return 0;	}	//	選択範囲が無かった


//アンドゥバッファリングの準備
	iLct = j - i + 1;	//	含まれる行なので、数えるの注意
	cbSize = DocSelectTextGetAlloc( D_UNI | bSqSel, (LPVOID *)(&ptText), NULL );
	pstPt = (LPPOINT)malloc( iLct * sizeof(POINT) );
	ZeroMemory( pstPt, iLct * sizeof(POINT) );
	k = iLct - 1;

	bCrLf = iLct - 1;

	dBeginY = i;	//	選択肢のある行

	itLine = (*gitFileIt).vcCont.at( gixFocusPage ).ltPage.begin();
	std::advance( itLine, j );

	for( ; i <= j; j--, k--, itLine-- )//beginを超えたらアウツ！
	{
		//	continueは使えない・

		iMozis = itLine->vcLine.size( );
		if( 0 < iMozis )
		{
			itLtr = itLine->vcLine.begin(  );
			itEnd = itLine->vcLine.end(  );
			itHead = itEnd;
			itTail = itEnd;

			dBeginX = 0;

			//	最初の選択部分を検索
			for( ; itLtr != itEnd; itLtr++ )
			{
				if( CT_SELECT & itLtr->mzStyle )
				{
					itHead =  itLtr;
					break;
				}

				dBeginX += itLtr->rdWidth;	//	意味があるのは最後のところなので、常時上書きでおｋ
			}

			//	選択されてない所まで検索
			for( ; itLtr != itEnd; itLtr++ )
			{
				if( !(CT_SELECT & itLtr->mzStyle) )
				{
					itTail =  itLtr;
					break;
				}
			}
		}

		pstPt[k].x = dBeginX;
		pstPt[k].y = j;

		if( 0 < iMozis )
		{
			//	該当範囲を削除・末端は、該当部分の直前までが対象・末端自体は非対象
			itLine->vcLine.erase( itHead, itTail );
		}

		//	改行が含まれていたら
		if( CT_SELRTN & itLine->dStyle ){	DocLineCombine( j );	}

		DocLineParamGet( j, NULL, NULL );	//	バイト数再計算

		//	矩形の場合は、各行毎に面倒みないかん
		if( D_SQUARE & bSqSel ){	DocBadSpaceCheck( j );	}

		//	改行サクるとこれによりatが無効になる？
	
	//	iLines = DocNowFilePageLineCount( );	//	ページ全体の行数再設定？

		if( (*gitFileIt).vcCont.at( gixFocusPage ).ltPage.begin() == itLine )	break;
		//	位置的に末端だったらループせずに終わる
	}

	ViewSelPageAll( -1 );	//	選択範囲無くなる

	//	カーソル位置移動せないかん
	*pdDot = dBeginX;	*pdLine = dBeginY;

	//	最終的に残っている行のチェックだけすればいい
	if( !(D_SQUARE & bSqSel)  ){	DocBadSpaceCheck( dBeginY );	}

	if( bSqSel ){	SqnAppendSquare( &((*gitFileIt).vcCont.at( gixFocusPage ).stUndoLog), DO_DELETE, ptText, pstPt, iLct , bFirst );	}
	else{		SqnAppendString( &((*gitFileIt).vcCont.at( gixFocusPage ).stUndoLog), DO_DELETE, ptText, dBeginX, dBeginY, bFirst );	}

	FREE( ptText );

	FREE( pstPt );

#ifdef DO_TRY_CATCH
	}
	catch( exception &err ){	return (INT)ETC_MSG( err.what(), 0 );	}
	catch( ... ){	return (INT)ETC_MSG( ("etc error"), 0 );	}
#endif

	return bCrLf;
}
//-------------------------------------------------------------------------------------------------

/*!
	選択範囲を指定文字列で塗りつぶす
	@param[in]	ptBrush	ブラシ文字列・NULLなら空白
	@param[in]	pdDot	キャレットドット位置・書き換える必要がある
	@param[in]	pdLine	行番号・書き換える必要がある
	@return	非０塗った　０してない
*/
INT DocSelectedBrushFilling( LPTSTR ptBrush, PINT pdDot, PINT pdLine )
{
	UINT_PTR	cchSize;
	INT			i, j, dBeginX = 0, dBeginY = 0;
	INT			iLct, dTgtDot, dBgnDot, dNowDot;
	BOOLEAN		bFirst;

	LPTSTR		ptReplc = NULL, ptDeled;
//	INT			dZenSp, dHanSp, dUniSp;

	wstring		wsBuffer;
	LETR_ITR	itLtr, itEnd, itHead, itTail;

	LINE_ITR	itLine;

	bFirst = TRUE;

	i = (*gitFileIt).vcCont.at( gixFocusPage ).dSelLineTop;
	j = (*gitFileIt).vcCont.at( gixFocusPage ).dSelLineBottom;
	TRACE( TEXT("範囲確認[T%d - B%d]"), i, j );
	if( 0 > i ){	return 0;	}	//	選択範囲が無かった

	dBeginY = i;	//	選択肢のある行
	dBeginX = 0;

	//	壱行ずつ処理していく
	itLine = (*gitFileIt).vcCont.at( gixFocusPage ).ltPage.begin();
	std::advance( itLine, i );

	for( iLct = i; j >= iLct; iLct++, itLine++ )
	{
		//	同一行内の複数の選択区間をすべて処理する
		while( 0 < itLine->vcLine.size( ) )
		{
			itLtr  = itLine->vcLine.begin( );
			itEnd  = itLine->vcLine.end( );
			itHead = itEnd;
			itTail = itEnd;

			dBgnDot = 0;
			dTgtDot = 0;

			//	最初の選択部分を検索
			for( ; itLtr != itEnd; itLtr++ )
			{
				if( CT_SELECT & itLtr->mzStyle )
				{
					itHead  = itLtr;
					dTgtDot = itLtr->rdWidth;
					itLtr++;	//	次の文字を参照
					break;
				}
				dBgnDot += itLtr->rdWidth;
			}
			if( itHead == itEnd )	break;	//	この行にこれ以上選択文字なし

			if( bFirst ){	dBeginX = dBgnDot;	dBeginY = iLct;	}

			//	選択されてない所まで検索
			for( ; itLtr != itEnd; itLtr++ )
			{
				if( !(CT_SELECT & itLtr->mzStyle) )
				{
					itTail = itLtr;
					break;
				}
				dTgtDot += itLtr->rdWidth;	//	ドット数を確認
			}

			//	空白埋め指定時、前後に隣接する既存空白があれば巻き込んでドット幅の端数ズレを防ぐ
			if( !(ptBrush) )
			{
				while( itHead != itLine->vcLine.begin( ) )
				{
					LETR_ITR itPrev = itHead;
					itPrev--;
					if( TEXT(' ') == itPrev->cchMozi || TEXT('　') == itPrev->cchMozi || (0x2000 <= itPrev->cchMozi && itPrev->cchMozi <= 0x200B) )
					{
						dBgnDot -= itPrev->rdWidth;
						dTgtDot += itPrev->rdWidth;
						itHead   = itPrev;
					}
					else	break;
				}
				while( itTail != itEnd )
				{
					if( TEXT(' ') == itTail->cchMozi || TEXT('　') == itTail->cchMozi || (0x2000 <= itTail->cchMozi && itTail->cchMozi <= 0x200B) )
					{
						dTgtDot += itTail->rdWidth;
						itTail++;
					}
					else	break;
				}
			}

			//	当てはめるアレを計算する
			if( ptBrush )
			{
				ptReplc = BrushStringMake( dTgtDot, ptBrush );
			}
			else	//	空白指定ということ
			{
				ptReplc = DocPaddingSpaceMake( dTgtDot );
			}

			//	ここで、埋め文字列が作成不可なら、選択フラグだけ落として次へ
			if( !(ptReplc) )
			{
				for( itLtr = itHead; itLtr != itTail; itLtr++ ){	itLtr->mzStyle &= ~CT_SELECT;	}
				continue;
			}

			//	該当部分の内容を記録＜アンドゥ用
			wsBuffer.clear();
			for( itLtr = itHead; itLtr != itTail; itLtr++ )
			{
				wsBuffer += itLtr->cchMozi;
			}

			cchSize = wsBuffer.size( ) + 1;
			ptDeled = (LPTSTR)malloc( cchSize * sizeof(TCHAR) );
			StringCchCopy( ptDeled, cchSize, wsBuffer.c_str( ) );

			//	該当部分を削除
			itLine->vcLine.erase( itHead, itTail );
			//	ブラシ文字列で埋める
			StringCchLength( ptReplc, STRSAFE_MAX_CCH, &cchSize );
			dNowDot = dBgnDot;
			DocStringAdd( &dNowDot, &iLct, ptReplc, cchSize );

			SqnAppendString( &((*gitFileIt).vcCont.at( gixFocusPage ).stUndoLog), DO_DELETE, ptDeled, dBgnDot, iLct, bFirst );	bFirst = FALSE;
			SqnAppendString( &((*gitFileIt).vcCont.at( gixFocusPage ).stUndoLog), DO_INSERT, ptReplc, dBgnDot, iLct, bFirst );

			FREE( ptDeled );
			FREE( ptReplc );

			ViewRedrawSetLine( iLct );
		}
	}

	ViewSelPageAll( -1 );	//	選択範囲無くなる

	//	カーソル位置移動せないかん
	*pdDot = dBeginX;	*pdLine = dBeginY;

	return 1;
}
//-------------------------------------------------------------------------------------------------

#pragma message ("指定行選択範囲確保、必要になったら作る")
#if 0
/*!
	指定行の選択範囲をテキストで確保する
	@param[in]	itLine	指定行のイテレータ
	@param[in]	bStyle	ユニコードかシフトJISか
	@param[out]	*pText	確保した領域を返す・ワイド文字かマルチ文字になる・NULLだと必要バイト数を返すのみ
	@param[out]	*piDot	選択範囲開始位置ドットを返す
	@param[out]	*piMozi	選択範囲のユニコード文字数を返す
	@return				確保したバイト数・NULLターミネータも含む
*/
INT DocSelectLineSelTextAlloc( LINE_ITR itLine, UINT bStyle, LPVOID *pText, PINT piDot, PINT piMozi )
{

	return 0;
}
//-------------------------------------------------------------------------------------------------
#endif

/*!
	ページ全体から、選択されている文字列を確保する・freeは呼んだ方でやる
	@param[in]	bStyle	１ユニコードかシフトJISで、矩形かどうか
	@param[out]	*pText	確保した領域を返す・ワイド文字かマルチ文字になる・NULLだと必要バイト数を返すのみ
	@param[out]	*pstPt	選択範囲の行番号と開始ドット位置をメモリして返す・開放は呼んだほうでやる・NULLなら何もしない
	@return				確保したバイト数・NULLターミネータも含む
*/
INT DocSelectTextGetAlloc( UINT bStyle, LPVOID *pText, LPPOINT *pstPt )
{
	//	指定行の指定範囲をコピーするようにすればいい
	//	SJISの場合は、ユニコード文字は&#ddddd;で確保される
	//	もしかしたら&#xhhhh;かもしれない

	UINT_PTR	iLines, i, j, iLetters;
	INT_PTR		iSize, cchSz;
	INT			d, k, m, iLn;
	BOOLEAN		bNoSel;
	LPPOINT		pstPoint = NULL;

	string	srString;	//	ユニコード・シフトJISで確保
	wstring	wsString;

	LINE_ITR	itLine;

	srString.clear( );
	wsString.clear( );

	//	ページ全体の行数
	iLines = DocNowFilePageLineCount( );
	//	開始地点から開始
	d = (*gitFileIt).vcCont.at( gixFocusPage ).dSelLineTop;
	k = (*gitFileIt).vcCont.at( gixFocusPage ).dSelLineBottom;
	TRACE( TEXT("選択内容確保[%d - %d]"), d, k );
	if( 0 > d ){	d = 0;	}
	if( 0 > k ){	k = iLines -  1;	}

	if( pstPt )
	{
		iLn = k - d + 1;	//	行の数
		if( 0 < iLn ){	pstPoint = (LPPOINT)malloc( iLn * sizeof(POINT) );	}
		*pstPt = pstPoint;
	}

	itLine = (*gitFileIt).vcCont.at( gixFocusPage ).ltPage.begin();
	std::advance( itLine, d );

	for( m = 0, i = d; iLines > i; i++, m++, itLine++ )
	{
		if( pstPoint  ){	pstPoint[m].x = 0;	pstPoint[m].y = i;	}

		//	各行の文字数
		iLetters = itLine->vcLine.size( );

		bNoSel = TRUE;
		for( j = 0; iLetters > j; j++ )
		{
			//	選択されている部分を文字列に確保
			if( CT_SELECT & itLine->vcLine.at( j ).mzStyle )
			{
				bNoSel = FALSE;

				if( bStyle & D_UNI )	wsString += itLine->vcLine.at( j ).cchMozi;
				else	srString +=  string( itLine->vcLine.at( j ).acSjis );
			}

			if( bNoSel && pstPt )	pstPoint[m].x += itLine->vcLine.at( j ).rdWidth;
		}

		if( bStyle & D_SQUARE  )	//	矩形のときは容赦なく改行
		{
			if( bStyle & D_UNI )	wsString += wstring( CH_CRLFW );
			else					srString +=  string( CH_CRLFA );
		}
		else
		{
			//	改行が含まれていたらその分確保
			if( CT_SELRTN & itLine->dStyle )
			{
				if( bStyle & D_UNI )	wsString += wstring( CH_CRLFW );
				else					srString +=  string( CH_CRLFA );
			}
		}

		//	選択範囲末端までイッたらおしまい
		if( (INT)i == (*gitFileIt).vcCont.at( gixFocusPage ).dSelLineBottom )	break;
	}


	if( bStyle & D_UNI )	//	ユニコードである
	{
		cchSz = wsString.size( ) + 1;	//	NULLターミネータ分足す
		iSize = cchSz * sizeof(TCHAR);	//	ユニコードなのでバイト数は２倍である

		if( pText )
		{
			*pText = (LPTSTR)malloc( iSize );
			ZeroMemory( *pText, iSize );
			StringCchCopy( (LPTSTR)(*pText), cchSz, wsString.c_str( ) );
		}
	}
	else
	{
		iSize = srString.size( ) + 1;	//	NULLターミネータ分足す

		if( pText )
		{
			*pText = (LPSTR)malloc( iSize );
			ZeroMemory( *pText, iSize );
			StringCchCopyA( (LPSTR)(*pText), iSize, srString.c_str( ) );
		}
	}

	return iSize;
}
//-------------------------------------------------------------------------------------------------

/*!
	抽出対象領域を取り出す
	@param[in]	hInst	実存値
	@return		HRESULT	終了状態コード
*/
/*!
	ブラシ選択で空白文字（スキップ対象）かどうかを判定する
*/
static BOOLEAN IsBrushBlankMozi( TCHAR ch )
{
	if( TEXT(' ') == ch || TEXT('　') == ch || TEXT('\t') == ch )	return TRUE;
	if( 0x2000 <= ch && ch <= 0x200B )	return TRUE;
	return FALSE;
}
//-------------------------------------------------------------------------------------------------

/*!
	ブラシ選択開始時に、指定ドット位置の文字（または近傍の実文字）が選択済みか調べる
	@param[in]	nowDot	対象のドット位置
	@param[in]	rdLine	対象の行番号
	@return		非０選択済み　０未選択
*/
UINT DocBrushLetterSelStateGet( INT nowDot, INT rdLine )
{
	INT_PTR	iLines, iLength, i, bestIdx = -1;
	INT		dDot = 0, dNextDot = 0, bestDist = 9999;
	LINE_ITR	itLine;

	iLines = DocNowFilePageLineCount( );
	if( 0 > rdLine || iLines <= rdLine )	return 0;

	itLine = (*gitFileIt).vcCont.at( gixFocusPage ).ltPage.begin();
	std::advance( itLine, rdLine );
	if( (*gitFileIt).vcCont.at( gixFocusPage ).ltPage.end() == itLine )	return 0;

	iLength = itLine->vcLine.size();
	if( 0 >= iLength )	return 0;

	for( i = 0; iLength > i; i++ )
	{
		dNextDot = dDot + itLine->vcLine.at( i ).rdWidth;
		if( dDot <= nowDot && nowDot < dNextDot )
		{
			if( !(IsBrushBlankMozi( itLine->vcLine.at( i ).cchMozi )) )
			{
				return (CT_SELECT & itLine->vcLine.at( i ).mzStyle) ? 1 : 0;
			}
		}
		//	近傍（±5dot）の実文字を探す
		if( !(IsBrushBlankMozi( itLine->vcLine.at( i ).cchMozi )) )
		{
			INT dist = 0;
			if( nowDot < dDot )			dist = dDot - nowDot;
			else if( nowDot >= dNextDot )	dist = nowDot - dNextDot + 1;
			if( dist <= 5 && dist < bestDist )
			{
				bestDist = dist;
				bestIdx  = i;
			}
		}
		dDot = dNextDot;
	}

	if( 0 <= bestIdx )
	{
		return (CT_SELECT & itLine->vcLine.at( bestIdx ).mzStyle) ? 1 : 0;
	}

	return 0;
}
//-------------------------------------------------------------------------------------------------

/*!
	ブラシ選択で指定行のドット区間にある実文字の選択状態をON/OFFする
	@param[in]	dBgnDot	開始ドット位置
	@param[in]	dEndDot	終了ドット位置
	@param[in]	rdLine	対象の行番号
	@param[in]	dForce	＋選択ON（実文字のみ）　ー選択OFF（全文字）
	@return		変更されたドット幅
*/
INT DocBrushRangeSelStateToggle( INT dBgnDot, INT dEndDot, INT rdLine, INT dForce )
{
	INT_PTR	iLines, iLength, i, bestIdx = -1;
	INT		dDot = 0, dNextDot = 0, dMinRedraw = 99999, dMaxRedraw = -1;
	INT		midDot, bestDist = 9999, dBestDot = 0, dBestNext = 0;
	UINT	dStyle, maeSty;
	BOOLEAN	bHitAny = FALSE;
	RECT	rect;
	LINE_ITR	itLine;

	iLines = DocNowFilePageLineCount( );
	if( 0 > rdLine || iLines <= rdLine )	return 0;

	itLine = (*gitFileIt).vcCont.at( gixFocusPage ).ltPage.begin();
	std::advance( itLine, rdLine );
	if( (*gitFileIt).vcCont.at( gixFocusPage ).ltPage.end() == itLine )	return 0;

	iLength = itLine->vcLine.size();
	if( 0 >= iLength )	return 0;

	if( dBgnDot > dEndDot )
	{
		INT tmp = dBgnDot;	dBgnDot = dEndDot;	dEndDot = tmp;
	}
	if( 0 > dBgnDot )	dBgnDot = 0;
	midDot = (dBgnDot + dEndDot) / 2;

	for( i = 0; iLength > i; i++ )
	{
		dNextDot = dDot + itLine->vcLine.at( i ).rdWidth;

		//	区間 [dBgnDot, dEndDot] と文字領域 [dDot, dNextDot) の重なり判定
		if( dNextDot > dBgnDot && dDot <= dEndDot )
		{
			BOOLEAN bIsBlank = IsBrushBlankMozi( itLine->vcLine.at( i ).cchMozi );
			if( 0 < dForce )
			{
				if( !(bIsBlank) )
				{
					bHitAny = TRUE;
					maeSty = itLine->vcLine.at( i ).mzStyle;
					dStyle = maeSty | CT_SELECT;
					itLine->vcLine.at( i ).mzStyle = dStyle;
					if( maeSty != dStyle )
					{
						gdSelByte += itLine->vcLine.at( i ).mzByte;
						if( dDot < dMinRedraw )		dMinRedraw = dDot;
						if( dNextDot > dMaxRedraw )	dMaxRedraw = dNextDot;
					}
				}
			}
			else if( 0 > dForce )
			{
				bHitAny = TRUE;
				maeSty = itLine->vcLine.at( i ).mzStyle;
				dStyle = maeSty & ~CT_SELECT;
				itLine->vcLine.at( i ).mzStyle = dStyle;
				if( maeSty != dStyle )
				{
					gdSelByte -= itLine->vcLine.at( i ).mzByte;
					if( 0 > gdSelByte )	gdSelByte = 0;
					if( dDot < dMinRedraw )		dMinRedraw = dDot;
					if( dNextDot > dMaxRedraw )	dMaxRedraw = dNextDot;
				}
			}
		}

		//	細い文字クリック時の吸い付き候補（中心から±5dot以内の実文字）
		if( !(IsBrushBlankMozi( itLine->vcLine.at( i ).cchMozi )) )
		{
			INT dist = 0;
			if( midDot < dDot )			dist = dDot - midDot;
			else if( midDot >= dNextDot )	dist = midDot - dNextDot + 1;
			if( dist <= 5 && dist < bestDist )
			{
				bestDist  = dist;
				bestIdx   = i;
				dBestDot  = dDot;
				dBestNext = dNextDot;
			}
		}

		dDot = dNextDot;
	}

	//	クリック位置がたまたま文字脇の微小空白だった場合、直近の実文字1個をヒットさせる
	if( !(bHitAny) && (dEndDot - dBgnDot <= 8) && (0 <= bestIdx) )
	{
		maeSty = itLine->vcLine.at( bestIdx ).mzStyle;
		if( 0 < dForce )	dStyle = maeSty | CT_SELECT;
		else			dStyle = maeSty & ~CT_SELECT;
		itLine->vcLine.at( bestIdx ).mzStyle = dStyle;
		if( maeSty != dStyle )
		{
			if( CT_SELECT & dStyle )	gdSelByte += itLine->vcLine.at( bestIdx ).mzByte;
			else						gdSelByte -= itLine->vcLine.at( bestIdx ).mzByte;
			if( 0 > gdSelByte )	gdSelByte = 0;
			dMinRedraw = dBestDot;
			dMaxRedraw = dBestNext;
		}
	}

	if( 0 <= dMaxRedraw )
	{
		rect.left   = dMinRedraw;
		rect.top    = rdLine * LINE_HEIGHT;
		rect.right  = dMaxRedraw;
		rect.bottom = rect.top + LINE_HEIGHT;
		ViewRedrawSetRect( &rect );
		DocSelectedByteStatus( );
	}

	return (0 <= dMaxRedraw) ? (dMaxRedraw - dMinRedraw) : 0;
}
//-------------------------------------------------------------------------------------------------

/*!
	抽出対象領域を文字列として動的確保して返す（呼び出し側でFREEすること）
	@return	LPTSTR	抽出された文字列（選択がない場合はNULL）
*/
LPTSTR DocExtractStringAlloc( VOID )
{
	INT		dOffDot, dCount;
	BOOLEAN	bLnFirst, bMzFirst, bIsVoid, bHasNonBlankVoid;
	LPTSTR	ptSpace, ptString;
	UINT_PTR	cch;

	LINE_ITR	itLnFirst, itLnLast, itLnErate, itLnEnd;
	LETR_ITR	itMozi, itMzEnd;

	wstring	wsBuffer, wsVoidOrig;

	if( 0 >= DocNowFilePageCount( ) )	return NULL;

	itLnErate = (*gitFileIt).vcCont.at( gixFocusPage ).ltPage.begin();
	itLnEnd   = (*gitFileIt).vcCont.at( gixFocusPage ).ltPage.end();
	itLnFirst = itLnErate;
	itLnLast  = itLnEnd;

	dOffDot = DocPageMaxDotGet( -1, -1 );
	bLnFirst = TRUE;

	for( ; itLnEnd != itLnErate; itLnErate++ )
	{
		itMozi  = itLnErate->vcLine.begin();
		itMzEnd = itLnErate->vcLine.end();
		dCount  = 0;

		for( ; itMzEnd != itMozi; itMozi++ )
		{
			if( CT_SELECT & itMozi->mzStyle )
			{
				if( bLnFirst )
				{
					itLnFirst = itLnErate;
					bLnFirst  = FALSE;
				}
				itLnLast = itLnErate;
				if( dOffDot > dCount )	dOffDot = dCount;
				break;
			}
			dCount += itMozi->rdWidth;
		}
	}
	if( itLnLast != itLnEnd )	itLnLast++;
	if( bLnFirst )	return NULL;

	wsBuffer.clear();

	for( itLnErate = itLnFirst; itLnLast != itLnErate; itLnErate++ )
	{
		itMozi  = itLnErate->vcLine.begin();
		itMzEnd = itLnErate->vcLine.end();

		bMzFirst = TRUE;
		bIsVoid  = FALSE;
		bHasNonBlankVoid = FALSE;
		dCount   = 0;
		wsVoidOrig.clear();

		for( ; itMzEnd != itMozi; itMozi++ )
		{
			if( CT_SELECT & itMozi->mzStyle )
			{
				if( bIsVoid )
				{
					if( bMzFirst )
					{
						dCount -= dOffDot;
						if( 0 > dCount )	dCount = 0;
						ptSpace = DocPaddingSpaceMake( dCount );
						if( ptSpace )
						{
							wsBuffer += ptSpace;
							FREE(ptSpace);
						}
					}
					else if( !(bHasNonBlankVoid) )
					{
						//	選択文字間の未選択部分が元から空白のみだった場合は元の空白を完全維持
						wsBuffer += wsVoidOrig;
					}
					else
					{
						ptSpace = DocPaddingSpaceMake( dCount );
						if( ptSpace )
						{
							wsBuffer += ptSpace;
							FREE(ptSpace);
						}
					}
				}

				bMzFirst = FALSE;
				wsBuffer += itMozi->cchMozi;
				dCount   = 0;
				bIsVoid  = FALSE;
				bHasNonBlankVoid = FALSE;
				wsVoidOrig.clear();
			}
			else
			{
				dCount += itMozi->rdWidth;
				bIsVoid = TRUE;
				wsVoidOrig += itMozi->cchMozi;
				if( !(IsBrushBlankMozi( itMozi->cchMozi )) )
				{
					bHasNonBlankVoid = TRUE;
				}
			}
		}

		wsBuffer += CH_CRLFW;
	}

	cch = wsBuffer.size( ) + 1;
	ptString = (LPTSTR)malloc( cch * sizeof(TCHAR) );
	if( ptString )
	{
		StringCchCopy( ptString, cch, wsBuffer.c_str( ) );
	}
	return ptString;
}
//-------------------------------------------------------------------------------------------------

/*!
	抽出対象領域を取り出す
	@param[in]	hInst	実存値
	@return		HRESULT	終了状態コード
*/
HRESULT DocExtractExecute( HINSTANCE hInst )
{
	LPTSTR		ptString;
	UINT_PTR	cch;

	ptString = DocExtractStringAlloc( );
	if( !(ptString) )	return S_FALSE;

	StringCchLength( ptString, STRSAFE_MAX_CCH, &cch );
	cch += 1;

	if( hInst )	//	実存してるならレイヤボックスへ
	{
		LayerBoxVisibalise( hInst, ptString, 0x00 );
	}
	else	//	ないならクルッペボード
	{
		DocClipboardDataSet( ptString, cch * sizeof(TCHAR), D_UNI );
	}

	FREE(ptString);

	return S_OK;
}
//-------------------------------------------------------------------------------------------------

