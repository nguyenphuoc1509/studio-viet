import type React from 'react';
import {Interactive, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';

// Mot o Vietsub: khung nen che chu goc + chu Viet. Moi cau la 1 khoi rieng tren dong thoi gian Studio.
type Props = {
	readonly children?: React.ReactNode;
	readonly style?: React.CSSProperties;
	readonly chuTu?: number; // khung hien truoc, chu hien tu khung hinh nay (tinh tu dau khoi)
	readonly chuBot?: number; // tat chu som hon cuoi khoi bao nhieu khung hinh
	readonly moVao?: boolean; // khung mo dan o dau (false khi noi tiep cau truoc)
	readonly moRa?: boolean; // khung mo dan o cuoi (false khi cau sau noi tiep)
	readonly vienChu?: boolean; // vien den quanh chu (dung khi khong co khung nen)
	readonly lamMo?: boolean; // lam mo hinh phia sau khung
	readonly tuKhung?: string; // "trai,tren,rong,cao" cua khung cau truoc de chuyen muot
};

const KhungPhuDeInner = ({
	children,
	style,
	chuTu = 0,
	chuBot = 0,
	moVao = true,
	moRa = true,
	vienChu = false,
	lamMo = false,
	tuKhung = '',
}: Props) => {
	const frame = useCurrentFrame();
	const {fps, durationInFrames} = useVideoConfig();
	const s = style ?? {};
	const vao = moVao ? Math.max(1, Math.round(fps * 0.12)) : 0;
	const ra = moRa ? Math.max(1, Math.round(fps * 0.14)) : 0;
	const hienKhung =
		Math.min(
			vao ? interpolate(frame, [0, vao], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}) : 1,
			ra
				? interpolate(frame, [durationInFrames - ra, durationInFrames], [1, 0], {
						extrapolateLeft: 'clamp',
						extrapolateRight: 'clamp',
					})
				: 1,
		) * (typeof s.opacity === 'number' ? s.opacity : 1);
	const hetChu = durationInFrames - chuBot;
	const mo = Math.max(1, Math.round(fps * 0.08));
	const hienChu = Math.min(
		interpolate(frame, [chuTu, chuTu + mo], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}),
		interpolate(frame, [hetChu - mo, hetChu], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}),
	);
	// chuyen muot vi tri/kich thuoc tu khung cau truoc (khi hai cau noi nhau)
	const truoc = tuKhung.split(',').map(Number);
	const chuyen = Math.max(1, Math.round(fps * 0.12));
	const t = truoc.length === 4 && truoc.every(Number.isFinite)
		? interpolate(frame, [0, chuyen], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})
		: 1;
	const pha = (dau: number | undefined, cuoi: unknown) =>
		typeof cuoi === 'number' && dau !== undefined && t < 1 ? dau + (cuoi - dau) * t : cuoi;
	return (
		<div
			style={{
				...s,
				position: 'absolute',
				left: pha(truoc[0], s.left) as number,
				top: pha(truoc[1], s.top) as number,
				width: pha(truoc[2], s.width) as number,
				height: pha(truoc[3], s.height) as number,
				opacity: hienKhung,
				display: 'flex',
				alignItems: 'center',
				justifyContent: 'center',
				boxSizing: 'border-box',
				backdropFilter: lamMo ? 'blur(14px)' : undefined,
			}}
		>
			<div
				style={{
					opacity: hienChu,
					textAlign: 'center',
					textWrap: 'balance',
					lineHeight: 1.16,
					width: '100%',
					padding: '0 0.3em',
					WebkitTextStroke: vienChu ? '0.12em black' : undefined,
					paintOrder: 'stroke fill',
				}}
			>
				{children}
			</div>
		</div>
	);
};

export const KhungPhuDe = Interactive.create({
	Component: KhungPhuDeInner,
	layout: 'none',
	schema: {
		children: {type: 'string', default: '', description: 'Chữ Vietsub'},
		'style.left': {type: 'number', default: 0, step: 1, description: 'Khung: cách trái (px)', hiddenFromList: false},
		'style.top': {type: 'number', default: 0, step: 1, description: 'Khung: cách trên (px)', hiddenFromList: false},
		'style.width': {type: 'number', default: 600, min: 10, step: 1, description: 'Khung: rộng (px)', hiddenFromList: false},
		'style.height': {type: 'number', default: 100, min: 10, step: 1, description: 'Khung: cao (px)', hiddenFromList: false},
		...Interactive.textSchema,
		...Interactive.backgroundSchema,
		...Interactive.borderRadiusSchema,
		chuTu: {type: 'number', default: 0, min: 0, step: 1, integer: true, description: 'Chữ hiện sau (khung hình)', hiddenFromList: false},
		chuBot: {type: 'number', default: 0, min: 0, step: 1, integer: true, description: 'Chữ tắt sớm (khung hình)', hiddenFromList: false},
		moVao: {type: 'boolean', default: true, description: 'Khung hiện dần'},
		moRa: {type: 'boolean', default: true, description: 'Khung tắt dần'},
		vienChu: {type: 'boolean', default: false, description: 'Viền đen quanh chữ'},
		lamMo: {type: 'boolean', default: false, description: 'Làm mờ hình sau khung'},
		tuKhung: {type: 'hidden'},
	},
});
