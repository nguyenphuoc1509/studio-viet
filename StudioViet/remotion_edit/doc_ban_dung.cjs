// Doc ban dung (src/du_an/<ma>.tsx) sau khi sua trong Remotion Studio -> JSON cho Studio Viet xuat nhanh bang ffmpeg.
// Dung trinh phan tich TypeScript nen doc dung ca khi Studio dinh dang lai file.
const fs = require('fs');
const ts = require('typescript');
const file = process.argv[2];
const sf = ts.createSourceFile(file, fs.readFileSync(file, 'utf8'), ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
const canhBao = [];
function giaTri(n) {
	if (!n) return true; // thuoc tinh khong co gia tri = true
	if (ts.isJsxExpression(n)) return giaTri(n.expression);
	if (ts.isStringLiteral(n) || ts.isNoSubstitutionTemplateLiteral(n)) return n.text;
	if (ts.isNumericLiteral(n)) return Number(n.text);
	if (ts.isPrefixUnaryExpression(n) && n.operator === ts.SyntaxKind.MinusToken) {
		const v = giaTri(n.operand);
		return typeof v === 'number' ? -v : undefined;
	}
	if (ts.isParenthesizedExpression(n)) return giaTri(n.expression);
	if (n.kind === ts.SyntaxKind.TrueKeyword) return true;
	if (n.kind === ts.SyntaxKind.FalseKeyword) return false;
	if (ts.isCallExpression(n) && n.expression.getText() === 'staticFile') return {file: giaTri(n.arguments[0])};
	if (ts.isObjectLiteralExpression(n)) {
		const o = {};
		for (const p of n.properties) {
			if (ts.isPropertyAssignment(p)) o[p.name.getText().replace(/['"]/g, '')] = giaTri(p.initializer);
		}
		return o;
	}
	return {bieuThuc: n.getText().slice(0, 120)}; // vd interpolate(...) -> khong xuat nhanh duoc
}
const ketQua = {khoi: []};
function duyet(n, track) {
	if (ts.isJsxElement(n) || ts.isJsxSelfClosingElement(n)) {
		const mo = ts.isJsxElement(n) ? n.openingElement : n;
		const ten = mo.tagName.getText();
		const tt = {};
		for (const a of mo.attributes.properties) {
			if (ts.isJsxAttribute(a)) tt[a.name.getText()] = giaTri(a.initializer);
			else canhBao.push(`${ten}: thuoc tinh trai (spread)`);
		}
		if (ten === 'Track') track = tt.name || '';
		else if (ten !== 'Composition' && ten !== 'Fragment') {
			let chu = '';
			if (ts.isJsxElement(n)) {
				for (const c of n.children) {
					if (ts.isJsxText(c)) chu += c.text;
					else if (ts.isJsxExpression(c) && c.expression) {
						const v = giaTri(c.expression);
						if (typeof v === 'string' || typeof v === 'number') chu += v;
					}
				}
			}
			if (['KhungPhuDe', 'Audio', 'Video'].includes(ten)) ketQua.khoi.push({loai: ten, track, ...tt, chu: chu.replace(/\s+/g, ' ').trim()});
			else canhBao.push(`Khoi "${ten}" (${tt.name || ''}) them trong Studio chua xuat nhanh duoc`);
		}
	}
	ts.forEachChild(n, (c) => duyet(c, track));
}
duyet(sf, '');
// thong so composition
sf.forEachChild(function tim(n) {
	if ((ts.isJsxSelfClosingElement(n) || ts.isJsxElement(n))) {
		const mo = ts.isJsxElement(n) ? n.openingElement : n;
		if (mo.tagName.getText() === 'Composition') {
			for (const a of mo.attributes.properties) if (ts.isJsxAttribute(a)) ketQua[a.name.getText()] = giaTri(a.initializer);
		}
	}
	ts.forEachChild(n, tim);
});
ketQua.canhBao = canhBao;
process.stdout.write(JSON.stringify(ketQua));
