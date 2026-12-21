//! Fixed card positions in back-to-front order. A later slot can cover several
//! earlier ones. Requiring forward links makes cycles impossible.
use crate::Card;

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct SlotBoard {
    cards: Vec<Option<Card>>,
    covers: Vec<Vec<usize>>,
}

impl SlotBoard {
    pub fn new(cards: Vec<Card>, covers: Vec<Vec<usize>>) -> Result<Self, &'static str> {
        if cards.len() != covers.len()
            || covers.iter().enumerate().any(|(i, links)| {
                links.iter().enumerate().any(|(j, &link)| {
                    link <= i || link >= cards.len() || links[..j].contains(&link)
                })
            })
        {
            return Err("invalid covering slots");
        }
        Ok(Self {
            cards: cards.into_iter().map(Some).collect(),
            covers,
        })
    }

    pub fn cards(&self) -> &[Option<Card>] {
        &self.cards
    }

    pub fn exposed(&self, i: usize) -> bool {
        matches!(self.cards.get(i), Some(Some(_)))
            && self.covers[i].iter().all(|&j| self.cards[j].is_none())
    }

    /// Check the entire selection before removing any of its cards.
    pub fn take(&mut self, indices: &[usize]) -> Result<Vec<Card>, &'static str> {
        if indices.is_empty()
            || indices
                .iter()
                .enumerate()
                .any(|(n, &i)| !self.exposed(i) || indices[..n].contains(&i))
        {
            return Err("select distinct exposed cards");
        }
        Ok(indices
            .iter()
            .map(|&i| self.cards[i].take().unwrap())
            .collect())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn shared_blocker_and_atomic_removal() {
        let cards: Vec<Card> = ["Ah", "As", "2s"].map(|s| s.parse().unwrap()).to_vec();
        for links in [
            vec![vec![3], vec![], vec![]],
            vec![vec![1], vec![0], vec![]],
            vec![vec![]],
            vec![vec![1, 1], vec![], vec![]],
        ] {
            assert!(SlotBoard::new(cards.clone(), links).is_err());
        }
        let mut b = SlotBoard::new(cards.clone(), vec![vec![2], vec![2], vec![]]).unwrap();
        let original = b.clone();
        for selection in [&[2, 2], &[2, 1], &[2, 3]] {
            assert!(b.take(selection).is_err());
            assert_eq!(b, original);
        }
        b.take(&[2]).unwrap();
        assert_eq!(b.take(&[0, 1]).unwrap(), cards[..2]);
        assert!(!b.exposed(2));
    }
}
